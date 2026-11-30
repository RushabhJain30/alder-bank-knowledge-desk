# Study guide

## Reading order

1. [compose.yaml](compose.yaml) shows the containers, network entry point, database volume, and configuration.
2. [frontend/src/main.tsx](frontend/src/main.tsx) contains the sign-in, Search and Ask forms, results, and deep-linked source preview.
3. [backend/src/main/java/bank/alder/Api.java](backend/src/main/java/bank/alder/Api.java) shows where the HTTP requests enter Spring Boot and how Ask reaches Python.
4. [DemoSessions.java](backend/src/main/java/bank/alder/DemoSessions.java) maps session cookies to employee identities.
5. [Documents.java](backend/src/main/java/bank/alder/Documents.java), the [SQL migration](backend/src/main/resources/db/migration/V1__documents.sql), and [seed.json](backend/src/main/resources/seed.json) show document, passage, and audience data. [SeedLoader.java](backend/src/main/java/bank/alder/SeedLoader.java) runs the transactional ingest at startup.
6. [agent/app.py](agent/app.py) implements the tool, bounded model loop, demo excerpts, and citation validation.
7. [checks/smoke.py](checks/smoke.py) tells the story again as assertions against the running stack.

## Trace an Ask request

Maya submits the annual leave question in React. The browser sends `POST /api/ask` with its HTTP-only cookie. Nginx forwards it to Spring Boot. `Api.ask` checks the session and the request parameters, then calls FastAPI on the Compose network with a service key and the same session token.

FastAPI turns the demo question into `annual leave allowance` by dropping filler words (`keywords` and `demo_queries` in `agent/app.py`). In Live AI, the model picks a keyword query and can retry with different terms up to the three-search limit. Both paths call `GET /api/search` with the original session cookie and department filter. Spring Boot resolves Maya from that cookie and applies the audience rule in SQL before returning passages. The lookup sorts current policies ahead of the archived version. The agent also drops archived results before forming an answer.

Demo mode returns the exact retrieved passage with its stable passage ID. Live mode checks each model-provided ID against this request’s retrieved passages and checks that its supporting quote is present. React builds the citation URL with both the document and passage IDs. Opening the link loads `GET /api/documents/{id}` and highlights the matching paragraph from the document's ordered passages. Changing the employee with that URL open triggers another permission-checked lookup.

## Design choices

- Java owns the access decision and data model. Python can request retrieval through the user-scoped API and only sees results that API returns.
- PostgreSQL stores documents and search passages together. This keeps the demo small and lets you inspect and explain ranking with SQL.
- Search returns the best matching passage per document. Opening the document shows all its ordered passages. The wire example maps to `domestic wire transfer cutoff` in Demo excerpts mode. Noah can retrieve the cutoff passage, while Maya's search returns no matching documents.
- The deployment separates services for learning purposes. Browser requests share one origin to simplify session cookies.

## Exercises

1. Add a Technology runbook with two passages. Rebuild the backend, then try a query that matches only the second passage. Follow the result to the full document.
2. Add a keyboard shortcut that focuses the query field outside text inputs. Verify it on both tabs and preserve the existing Tab order.
3. Read the simulated model tests in [checks/test_agent.py](checks/test_agent.py). Add a case where the model returns a valid passage ID and quote with an empty claim.
