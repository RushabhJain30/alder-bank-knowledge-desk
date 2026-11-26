"""Check the live tool loop with a simulated provider and retrieval API."""
import asyncio
import json
import unittest

import httpx

from app import Search, live, validate_claims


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


if __name__ == "__main__":
    unittest.main()
