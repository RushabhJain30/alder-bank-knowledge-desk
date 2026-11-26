"""Exercise the public HTTP contract against a running stack."""
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.getenv("APP_URL", "http://localhost:8080")
WIRE = "A customer requested a wire transfer after today’s cutoff. What should I tell them?"
LEAVE = "What is the annual leave allowance?"


def browser():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(client, path, data=None, status=200):
    payload = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + path, data=payload, headers={"Content-Type": "application/json"})
    try:
        response = client.open(req, timeout=8)
    except urllib.error.HTTPError as error:
        if error.code != status:
            raise
        return None
    with response:
        assert response.status == status, (path, response.status, status)
        return json.load(response)


def search(client, query, department=""):
    return request(client, "/api/search?" + urllib.parse.urlencode({"q": query, "department": department}))


def ask(client, query, department=""):
    return request(client, "/api/ask", {"query": query, "department": department, "mode": "demo"})


def main():
    maya, noah = browser(), browser()
    for attempt in range(60):
        try:
            request(maya, "/api/health")
            break
        except (urllib.error.URLError, TimeoutError):
            if attempt == 59:
                raise
            time.sleep(2)

    request(maya, "/api/search?q=leave", status=401)
    request(maya, "/api/documents/leave-2026", status=401)
    request(maya, "/api/ask", {"query": LEAVE, "department": "", "mode": "demo"}, status=401)
    assert request(maya, "/api/session", {"employee": "maya"})["department"] == "People"
    assert request(noah, "/api/session", {"employee": "noah"})["department"] == "Payments"

    hits = search(maya, "annual leave", "People")
    assert [hit["id"] for hit in hits] == ["leave-2026", "leave-2024"], hits
    assert "⟦" in hits[0]["snippet"]
    assert search(maya, "annual leave", "Technology") == []
    assert search(maya, "wire transfer cutoff") == []
    assert search(noah, "wire transfer cutoff")[0]["id"] == "wire-cutoff"
    assert search(maya, "employee case review")[0]["id"] == "case-review"
    assert search(noah, "employee case review") == []
    print("PASS search ranking, matching snippets, department filters, and access")

    leave = ask(maya, LEAVE)
    claim = leave["claims"][0]
    source = claim["source"]
    assert leave["mode"] == "demo" and leave["status"] == "answered"
    assert leave["searches"][0]["query"] == "annual leave allowance"
    assert source["passageId"] == "leave-2026-1" and "24 working days" in claim["text"]
    assert claim["text"] == source["excerpt"]
    assert source["excerpt"] in request(maya, "/api/documents/" + source["id"])["body"]
    wire_claim = ask(noah, WIRE)["claims"][0]
    wire_source = wire_claim["source"]
    assert wire_source["id"] == "wire-cutoff" and wire_source["passageId"] == "wire-cutoff-1"
    assert "4:30 p.m. Eastern Time" in wire_claim["text"]
    assert "queues wires accepted after cutoff for the next business day" in wire_claim["text"]
    wire_document = request(noah, "/api/documents/wire-cutoff")
    assert {"id": wire_source["passageId"], "excerpt": wire_source["excerpt"]} in wire_document["passages"]
    assert ask(noah, WIRE, "Technology")["status"] == "insufficient"
    assert ask(maya, WIRE)["status"] == "insufficient"
    assert ask(maya, "What is the cafeteria schedule?")["status"] == "insufficient"
    print("PASS exact cited excerpts, search trace, filtering, and insufficient evidence")

    request(maya, "/api/documents/wire-cutoff", status=404)
    request(noah, "/api/documents/case-review", status=404)
    assert request(noah, "/api/documents/wire-cutoff")["id"] == "wire-cutoff"
    request(noah, "/api/session", {"employee": "maya"})
    request(noah, "/api/documents/wire-cutoff", status=404)
    print("PASS direct document links and employee switching")


if __name__ == "__main__":
    main()
