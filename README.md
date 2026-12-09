# Sales Intelligence Automator

Takes a list of leads (URLs or company names), researches them on the web, and generates an AI sales brief for each.

## Project structure

```
app/
├── main.py                    # FastAPI app, /health, and the web UI mounted at /
├── api/v1/
│   ├── router.py              # v1 router, mounted at /api/v1
│   └── endpoints/leads.py     # POST /api/v1/analyze
├── core/config.py             # settings loaded from .env
├── models/sales_brief.py      # request/response + LLM output schema
├── prompts/sales_brief_prompt.py
├── static/index.html          # web UI (enter/upload leads, run, view briefs)
└── services/
    └── llm.py                 # Gemini call with Google Search grounding, validated output
tests/test_analyze.py          # stubbed check: python -m tests.test_analyze
```

## Run

```bash
cp .env.example .env   # add your GEMINI_API_KEY
uv sync
uv run fastapi dev
```

Web UI at http://localhost:8000, API docs at http://localhost:8000/docs. Or with Docker: `docker compose up --build`.

## LLM usage

**Where it is used.** One Gemini call per lead, in `app/services/llm.py`. The same call researches the lead (Google Search grounding) and writes the brief as JSON constrained to the `SalesBrief` schema. The reply is then validated with pydantic, so a malformed answer becomes a per-lead error instead of bad data.

**Why this model and endpoint.** A cloud Gemini Flash-Lite model (set with `MODEL_NAME` in `.env`) because it has a free tier, built-in Google Search grounding (so there is no scraper to write and maintain), and native structured JSON output. A local model would need its own scraping/retrieval stack and local hardware.

**Limitations.**
- Free-tier quotas are small. When one is exceeded the lead comes back as `429 RESOURCE_EXHAUSTED`. Calls run one at a time (`Semaphore(1)`) and the error code is shown per lead.
- Research is limited to what Google Search surfaces. The app does not browse or navigate pages itself, so JS-heavy, blocked, or unknown companies come back with empty fields and `is_b2b_lead: false`.
- Strictness comes from the prompt (no guessing, null when unsupported, mixed evidence means not B2B) plus schema validation. Sources are not returned yet, so answers cannot be audited from the UI.
- Lead names and URLs are sent to Google's API.
