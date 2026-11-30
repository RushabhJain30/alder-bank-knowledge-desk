"""Check the live tool loop with a simulated provider and retrieval API."""
import asyncio
import json
import unittest

import httpx

from app import Search, demo, demo_queries, keywords, live, validate_claims


HIT = {
    "id": "leave-2026", "passageId": "leave-2026-1", "title": "Annual Leave Policy",
    "current": True, "excerpt": "The annual leave allowance is 24 working days.",
}


def tool_message(query, index):
    return {
        "content": None,
        "tool_calls": [{"id": f"call_{index}", "type": "function",
                        "function": {"name": "search", "arguments": json.dumps({"query": query})}}],
    }


class LiveToolTests(unittest.TestCase):
    def test_rephrases_and_preserves_session_and_filter(self):
        queries = []
        model_requests = []

        def route(request):
            if request.url.host == "api.openai.com":
                body = json.loads(request.content)
                model_requests.append(body)
                turn = len(model_requests)
                if turn == 1:
                    self.assertEqual(body["tool_choice"], "required")
                    message = tool_message("paid holiday entitlement", turn)
                elif turn == 2:
                    self.assertEqual(body["messages"][-1]["content"], "[]")
                    message = tool_message("annual leave allowance", turn)
                else:
                    evidence = json.loads(body["messages"][-1]["content"])
                    self.assertEqual(evidence[0]["passageId"], HIT["passageId"])
                    self.assertNotIn("alder_session", json.dumps(body))
                    message = {"content": json.dumps({"claims": [
                        {"text": "The allowance is 24 working days.",
                         "passageId": HIT["passageId"], "quote": HIT["excerpt"]},
                    ]})}
                return httpx.Response(200, json={"choices": [{"message": message}]})
            self.assertTrue(request.url.path.endswith("/api/search"))
            self.assertEqual(request.headers["Cookie"], "alder_session=synthetic-session")
            self.assertEqual(request.url.params["department"], "People")
            query = request.url.params["q"]
            queries.append(query)
            return httpx.Response(200, json=[HIT] if query == "annual leave allowance" else [])

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as client:
                search = Search(client, "synthetic-session", "People")
                claims = await live("What is my leave entitlement?", search, client, "fake-key")
                self.assertEqual(claims[0]["source"]["id"], HIT["id"])
                self.assertEqual(queries, ["paid holiday entitlement", "annual leave allowance"])
                self.assertEqual([item["count"] for item in search.trace], [0, 1])

        asyncio.run(run())

    def test_at_most_three_searches(self):
        search_calls = 0
        model_calls = 0

        def route(request):
            nonlocal search_calls, model_calls
            if request.url.host == "api.openai.com":
                model_calls += 1
                if model_calls == 4:
                    self.assertNotIn("tools", json.loads(request.content))
                return httpx.Response(200, json={"choices": [
                    {"message": tool_message(f"try {model_calls}", model_calls)},
                ]})
            search_calls += 1
            return httpx.Response(200, json=[])

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as client:
                search = Search(client, "synthetic-session", "")
                self.assertEqual(await live("Question", search, client, "fake-key"), [])
                self.assertEqual(len(search.trace), 3)

        asyncio.run(run())
        self.assertEqual(search_calls, 3)

    def test_unknown_id_and_fabricated_quote_are_rejected(self):
        passages = {HIT["passageId"]: HIT}
        for passage_id, quote in (
            ("some-other-passage", HIT["excerpt"]),
            (HIT["passageId"], "The allowance is 50 working days."),
        ):
            with self.subTest(passage_id=passage_id, quote=quote):
                output = json.dumps({"claims": [{"text": "Leave allowance", "passageId": passage_id, "quote": quote}]})
                self.assertEqual(validate_claims(output, passages), [])


WIRE_HIT = {
    "id": "wire-cutoff", "passageId": "wire-cutoff-1", "title": "Wire Transfer Cutoff Guide",
    "current": True, "excerpt": "The domestic wire transfer cutoff is 4:30 p.m. Eastern Time.",
}


class DemoModeTests(unittest.TestCase):
    def test_keywords_drop_filler_words(self):
        self.assertEqual(keywords("What is the annual leave allowance?"),
                         ["annual", "leave", "allowance"])
        self.assertEqual(keywords("How do I reset VPN access?"), ["reset", "vpn", "access"])

    def test_queries_run_from_longest_to_shortest(self):
        self.assertEqual(demo_queries("annual leave allowance"),
                         ["annual leave allowance", "annual leave", "leave allowance"])
        self.assertEqual(demo_queries("payroll"), ["payroll"])
        self.assertEqual(demo_queries("What is the?"), [])

    def run_demo(self, question, matching_query):
        asked = []

        async def fake_search(query):
            asked.append(query)
            return [WIRE_HIT] if query == matching_query else []

        return asyncio.run(demo(question, fake_search)), asked

    def test_any_phrasing_finds_the_passage_and_stops_at_first_hit(self):
        claims, asked = self.run_demo(
            "A customer requested a wire transfer after today's cutoff. What should I tell them?",
            "wire transfer cutoff")
        self.assertEqual(claims[0]["text"], WIRE_HIT["excerpt"])
        self.assertEqual(claims[0]["source"]["passageId"], "wire-cutoff-1")
        self.assertEqual(asked[-1], "wire transfer cutoff")
        self.assertEqual(asked[0], "customer requested wire transfer cutoff")

    def test_no_match_gives_no_answer(self):
        claims, asked = self.run_demo("What is the cafeteria schedule?", "nothing matches this")
        self.assertEqual(claims, [])
        self.assertEqual(asked, ["cafeteria schedule"])

    def test_search_count_is_bounded(self):
        _, asked = self.run_demo(" ".join(f"word{i}" for i in range(30)), "never")
        self.assertLessEqual(len(asked), 10)


if __name__ == "__main__":
    unittest.main()
