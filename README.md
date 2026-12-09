# Sales Intelligence Automator

Takes a list of leads (URLs or company names), researches them on the web, and generates an AI sales brief for each.

## Project structure

```
app/
├── main.py                    # FastAPI app and /health
├── api/v1/
│   ├── router.py              # v1 router, mounted at /api/v1
│   └── endpoints/leads.py     # POST /api/v1/analyze
├── core/config.py             # settings loaded from .env
├── models/sales_brief.py      # request/response + LLM output schema
├── prompts/sales_brief_prompt.py
└── services/
    ├── scraper.py             # fetch + clean website content
    └── llm.py                 # Gemini call, validated output
```

## Run

```bash
cp .env.example .env   # add your GEMINI_API_KEY
uv sync
uv run fastapi dev
```

API docs at http://localhost:8000/docs. Or with Docker: `docker compose up --build`.
