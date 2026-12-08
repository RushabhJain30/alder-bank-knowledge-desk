# Alder Bank Knowledge Desk

An internal knowledge desk for a fictional bank. Employees search policies, runbooks and payments guides, or ask a question and get an answer that cites the exact passage it came from. What each person can see depends on their role, and the check happens in SQL, not in the UI. All data is synthetic.

![Noah's answer about the wire transfer cutoff with the cited policy passage open](docs/knowledge-desk.png)

## Run locally

You need Docker with Compose v2. The smoke checks also need Python 3. These commands work in any shell.

```bash
docker compose up --build
```

Open http://localhost:8080 once Spring Boot finishes starting. Choose **Maya Chen · People** or **Noah Patel · Payments**. Select **Ask → Demo excerpts** for a demo that needs no API key. In another terminal, run the stack checks:

```bash
python checks/smoke.py
```

`docker compose down` stops the stack and keeps the database volume. Add `-v` to wipe it.

### Answer modes

**Demo excerpts** works for any question and needs no API key. It drops filler words, then searches progressively shorter phrases (for example `customer requested wire transfer cutoff`, then `wire transfer cutoff`) with the employee's own permissions, and returns the first matching current passage verbatim. It never writes text of its own, so it can quote a passage but cannot reason across several. If nothing matches, it says there is insufficient information.

**Live AI** uses the configured OpenAI model to choose search terms and compose an answer. It can make up to three searches, using the same employee permissions and department filter. The agent verifies the passage ID and the model's supporting quote against retrieved text.

Copy the sample configuration and edit `.env` locally. Set `OPENAI_API_KEY` and optionally `OPENAI_MODEL` to a model that supports function calling and JSON output. Run `docker compose up -d` to apply the configuration and choose **Live AI** in Ask. Live mode sends the question and retrieved synthetic passages to the configured OpenAI model.

```bash
cp .env.example .env
```

See [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) for the provider contract.

## Architecture

```mermaid
flowchart LR
  Browser["React + TypeScript"] -->|"Same-origin /api"| Proxy["Nginx"]
  Proxy --> API["Spring Boot"]
  Seed["Synthetic JSON seeds"] -->|"Transactional ingestion"| API
  API -->|"Permission-filtered SQL"| DB[("PostgreSQL")]
  API -->|"Ask + scoped session"| Agent["FastAPI"]
  Agent -->|"Read-only search with employee session"| API
  Agent -. "Optional live mode" .-> Model["OpenAI"]
```

Spring Boot resolves an opaque, one-hour demo session to an employee. SQL applies the same audience predicate to search and document lookup. Department filters narrow results independently of audience. Only Nginx exposes a host port, bound to loopback. The agent has no database connection or ingestion route. The demo account picker gives anyone on the local demo machine access to either synthetic employee account. A real deployment would need organization-managed identity and durable sessions.

Search uses PostgreSQL English stemming and ranks current documents first, followed by text relevance and publication date. Each document returns its best matching passage. Superseded policies remain available in Search and are excluded from Ask. [PostgreSQL full-text search controls](https://www.postgresql.org/docs/17/textsearch-controls.html)

## Sample questions and expected results

| Experience | Input | Expected result |
| --- | --- | --- |
| Search | Annual leave | Current 2026 policy first, superseded 2024 policy second |
| Ask | What is the annual leave allowance? | Both employees see the 24-working-day excerpt and a link |
| Ask | A customer requested a wire transfer after today’s cutoff. What should I tell them? | Noah sees the 4:30 p.m. Eastern Time cutoff and next-business-day queueing. Maya sees insufficient information |
| Ask | How do I reset VPN access? | Both employees see the VPN runbook excerpt |
| Ask | What is the cafeteria schedule? | Insufficient evidence for either employee |

## 60-second walkthrough

1. **0–15 seconds.** Choose Maya Chen and search for **annual leave**. Point out the effective dates and the current and superseded policies.
2. **15–30 seconds.** Switch to **Ask**, leave **Demo excerpts** selected, and click the wire-transfer example. Maya sees “I couldn’t find enough information in the documents you can access.”
3. **30–45 seconds.** Choose Noah Patel and click the same example. Point out the 4:30 p.m. Eastern Time cutoff and next-business-day queueing. Open the citation to highlight the supporting passage.
4. **45–60 seconds.** Switch to Maya with the source open. The same link now shows that the source is unavailable for this employee.

GitHub Actions builds the Compose stack and runs the HTTP smoke checks. See the [study guide](STUDY_GUIDE.md) for the request trace and exercises.
Working needs more Perfection.
