# Sales Intelligence Automator

Takes a list of leads (URLs or company names), reads each company's website (fetched and cleaned by the app, then analysed by Gemini), and produces a structured sales brief: company overview, core product/service, target customer, a strict B2B Yes/No decision, and three discovery questions. Every brief is saved to a local `sqlite.db`.

## Project structure

```
app/
├── main.py                    # FastAPI app, /health, creates sqlite.db on startup, serves the UI at /
├── api/v1/
│   ├── router.py              # v1 router, mounted at /api/v1
│   └── endpoints/
│       ├── leads.py           # POST /api/v1/analyze (research + save)
│       └── results.py         # GET  /api/v1/results (a page of saved briefs, with search + filter)
├── core/config.py             # settings loaded from .env
├── models/sales_brief.py      # request/response models + the LLM output schema (SalesBrief)
├── prompts/sales_brief_prompt.py
├── services/
│   ├── scraper.py             # fetches a URL lead's site (home + about/services/...), strips boilerplate
│   ├── llm.py                 # Gemini call on the scraped text (Google Search only as a fallback)
│   └── storage.py             # sqlite3 persistence (init_db / save / list_saved)
└── static/index.html          # web UI (enter/upload leads, run, view saved briefs)
tests/test_analyze.py          # stubbed end-to-end check (no Gemini call, temp database)
tests/test_scraper.py          # offline checks for the scraper (URL detection, link picking, cleaning, SSRF guard)
sqlite.db                      # created on first start, git-ignored
```

## Dependencies

- Python 3.12+ and [uv](https://docs.astral.sh/uv/) (installs everything below from `pyproject.toml` / `uv.lock`)
- Python packages: `fastapi[standard]`, `pydantic-settings`, `loguru`, `google-genai`, `httpx` (page fetching), `trafilatura` (boilerplate removal)
- `sqlite3` is part of the Python standard library, so storage needs nothing extra
- The web UI is one static HTML file with no build step and no JS libraries. It loads two typefaces (Bricolage Grotesque, Newsreader) from Google Fonts and falls back to system fonts when offline
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). No Google Cloud project or billing is needed

## Install and run

1. **Configure.** Copy the example env file and fill it in:

   ```bash
   cp .env.example .env
   ```

   | Variable | Required | Meaning |
   |---|---|---|
   | `GEMINI_API_KEY` | yes | Your free-tier API key from Google AI Studio |
   | `MODEL_NAME` | yes | Gemini model id, e.g. `gemini-3.1-flash-lite` |
   | `DB_PATH` | no | Where to put the SQLite file. Default: `sqlite.db` in the project root |

2. **Install and start.**

   ```bash
   uv sync
   uv run fastapi dev
   ```

   The web UI is at http://localhost:8000 and the interactive API docs at http://localhost:8000/docs.

   **`sqlite.db` is created automatically on first start**, together with its table. There is no migration or setup step. Delete the file to reset all saved data.

3. **Or with Docker:** `docker compose up --build`. The database lives in a Docker volume (`sales_data`, mounted at `/data`), so it survives rebuilds. The API key is passed in from `.env` (`env_file`).

4. **Tests (no Gemini call or network needed):** `uv run python -m tests.test_analyze` (the API and storage, Gemini stubbed) and `uv run python -m tests.test_scraper` (URL detection, link picking, boilerplate stripping, SSRF guard) each print `ok` when they pass. The API test uses a temporary database, so neither touches your `sqlite.db`.

## Using the web interface

The page has two panes: a queue of leads on the left (newest first, each with a **B2B** / **Not B2B** tag) and the open brief, or the **Add leads** form, on the right. On a phone it shows one pane at a time.

1. Click **Add leads** and type leads into the box, **one per line**. A lead can be a URL (`https://www.example.com`), a name with a location (`Acme Roofing & Construction, Dallas TX`), or both in one line (`Acme Roofing - acmeroofing.com - Dallas TX`): a URL anywhere in the line is picked up and the whole line is still given to the model as context. A lead with a URL is researched from the company's own site; a name-only lead needs Google Search access, which free-tier keys do not have (see [LLM usage](#llm-usage)), so it shows as **Failed** with "Could not be researched" (see step 4). Or choose a `.txt`/`.csv` file with one lead per line; its contents fill the box so you can edit them before running. The button shows how many leads will run; blank lines and duplicates are dropped.
2. Click **Analyze N leads**. Leads are processed one at a time. Each shows as Queued, then Researching, then its verdict in the queue, with a progress line like `Analyzing 3 of 15…`. The first finished brief opens by itself; you can read finished briefs while the rest run.
3. A brief opens under a band coloured by the verdict (green B2B, grey not B2B). It shows the one-sentence reason, company overview, core product or service, target customer, and the three **Questions to ask**. A field the sources did not support shows "Not found in sources". **Copy brief** and **Copy questions** put the text on the clipboard.
4. A lead that fails (for example `429 RESOURCE_EXHAUSTED` when the quota is used up) stays at the top of the queue as **Failed**, its pane shows the error and a **Try again** button, and the lead stays in the box so you can run it again. A lead the model could find nothing about (a made-up or too-generic name, a site that cannot be read and has no search results) is shown the same way, with "Could not be researched: " and the model's reason. Neither is stored, so a failed re-run never replaces a brief you already have.
5. The queue is read from `sqlite.db`, so it is still there after a page refresh or restart. It shows 10 briefs at a time; use **Previous** / **Next** under the list (it reads like `11–20 of 35`). The search box and the All / B2B / Not B2B filter run on the server, so they cover every saved brief and not just the page on screen, and they take you back to page 1. A brief you have open stays open while you page. The three counts always cover all saved briefs and refresh when a run finishes. Re-running a lead replaces its previous brief.

## API

| Method and path | What it does |
|---|---|
| `POST /api/v1/analyze` | Body `{"leads": ["...", "..."]}`. Researches each lead, saves each successful brief, returns one `{lead, status, brief, error}` per lead. `status` is `success` (brief saved), `unresearched` (nothing about the company was found: no brief, nothing saved, `error` holds the model's reason) or `error` (the call failed, e.g. quota: nothing saved, worth retrying) |
| `GET /api/v1/results` | One page of saved briefs, newest first. Query: `limit` (1–500, default 10), `skip` (briefs to skip before the page starts, default 0), `q` (case-insensitive text in the lead, overview, product or customer), `b2b` (`true` or `false`). Returns `{items: [{lead, brief, updated_at}], total, saved, b2b}`: `total` counts the briefs matching `q` and `b2b` (what the pages split up); `saved` and `b2b` count all briefs and the B2B ones, ignoring the filters |
| `GET /health` | Liveness check |

## Storage

One table, one row per lead:

```sql
CREATE TABLE briefs (
    lead       TEXT PRIMARY KEY,                       -- the lead exactly as entered
    brief      TEXT NOT NULL,                          -- SalesBrief as JSON
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP -- UTC
);
```

To look at the data directly:

```bash
sqlite3 sqlite.db "SELECT lead, json_extract(brief, '$.is_b2b_lead') FROM briefs"
```

## LLM usage

**Where it is used.** One Gemini call per lead, in `app/services/llm.py`. For a URL lead, `app/services/scraper.py` first fetches the homepage and up to three internal pages (links whose path contains `about`, `service`, `product`, `solution`, `pricing`, `industr` or `customer`), removes menus, footers, cookie banners and lines repeated across pages with trafilatura, and hands the cleaned text (at most 5,000 characters per page) to Gemini as the only evidence. Gemini replies with JSON constrained to the `SalesBrief` schema, and the reply is validated with pydantic, so a malformed answer becomes a per-lead error instead of bad data. A name-only lead, or a lead whose URL could not be read, is sent to Gemini with Google Search grounding instead. If the key has no grounding quota (a `429`, which is the case on the free tier), the model is told nothing could be researched and returns an empty brief with `is_b2b_lead: false` and that reason, rather than guessing, and the API reports that lead as `unresearched` without saving it.

**Why this model and endpoint.** A cloud Gemini Flash-Lite model through the Gemini API (set with `MODEL_NAME`): it is fast, runs on a free AI Studio key with no Google Cloud project, and supports native structured JSON output. A local model would need local hardware and the same scraping step. The LLM only analyses; fetching and cleaning the pages is done by the app, so the evidence the model sees is known and not whatever a search engine happens to return.

**Limitations.**
- Free-tier quotas apply. When one is exceeded the lead comes back as `429 RESOURCE_EXHAUSTED`. Calls run one at a time (`Semaphore(1)`) and the error code is shown per lead.
- The scraper reads static HTML only. JS-rendered sites, sites that block bots, parked domains (one of the assignment URLs is just a JavaScript redirect) and unreachable sites give no text and fall back as described above. It reads at most 4 pages, each capped at 2 MB of body and 15 s in total with at most 5 redirects (so a huge or endlessly slow page cannot tie up the server), and picks pages by URL keywords, so a site with unusual page names can miss its services page.
- Name-only leads cannot be researched on a free-tier key (no Google Search grounding). Give the app a website URL for a reliable result.
- "Could not be researched" is decided in code: a brief whose overview, product and target customer are all empty is reported as `unresearched` and not saved. A brief with even one of those filled in is saved, so a thin or partly wrong brief still gets through. Re-running a lead that is already saved replaces its brief when the new run succeeds, and leaves it alone when the new run finds nothing or fails.
- The B2B decision is lenient for mixed businesses: a plumber or lawn-care company that serves "residential and commercial" customers is marked B2B, because the prompt asks only whether the sources show the company sells to businesses.
- The URL in a lead is trusted. If a line names one company but carries another company's URL (`Acme Roofing, Dallas TX - piedmontmoving.com`), the brief describes the website and is saved under the line as typed. I tried a prompt rule to flag the mismatch and the model did not apply it, so it is not claimed as a safeguard. Checking the name against the page title in code is the fix.
- Strictness comes from the prompt (no guessing, null when unsupported, mixed evidence means not B2B) plus schema validation. There is no labelled test set yet, and the pages behind an answer are not returned or stored, so answers cannot be audited from the UI.
- Lead names, URLs and the fetched page text are sent to Google's API.
- **There is no authentication.** The web UI and the `/api/v1` endpoints are open to anyone who can reach the port: a caller can read or overwrite saved briefs, spend your Gemini quota, and make the server fetch public URLs. Run it on localhost or behind a gateway, and add an API-key dependency to the `analyze` and `results` routers before exposing it. Note that `docker compose` publishes port 8000 on all interfaces; use `127.0.0.1:8000:8000` in `docker-compose.yml` to keep it local.
- The fetcher only connects to public IP addresses, so a lead cannot be used to probe the host's network: each hostname is resolved once, every address is checked, and the connection is made to that exact IP (redirects included), which also rules out DNS rebinding. Private, loopback and link-local addresses are refused.

## Design notes

**Architecture and tool choices.** The browser UI posts leads to a FastAPI endpoint. For each lead the service fetches and cleans the company's website with its own scraper (`httpx` + `trafilatura`), makes one Gemini call that turns that text into the brief, validates the JSON against a pydantic model, and upserts it into SQLite. `GET /results` serves the stored briefs back to the UI. The code is split into `api` (one module per resource: `leads`, `results`), `services` (`scraper`, `llm`, `storage`), `models` and `prompts`, so each piece can be replaced on its own: the scraper could become a headless browser or a scraping API without touching the LLM code. One pydantic model, `SalesBrief`, is the LLM output contract, the API response and the storage format, so the three cannot drift apart. I chose `httpx` because it is async and already a FastAPI dependency; `trafilatura` because it is built to drop navigation, footers, cookie banners and repeated boilerplate and keep the main text, which is more reliable across different site layouts than CSS selectors I would write by hand; Gemini on a free key for the analysis; the standard-library `sqlite3` module because it needs no server and the file is created on first start; and a single static HTML page because the brief only asks for a simple interface. For a CRM or internal-app integration the seams are the versioned `/api/v1` API with a stable JSON schema, and `storage.py`, whose three functions are the only code that knows about SQLite and could be pointed at Postgres.

**Edge cases and keeping the LLM strict.** The first URL found anywhere in a lead (`https://...`, `www...`, or a bare domain on a common TLD such as `example.com`; e-mail addresses are ignored) is the one fetched, and the rest of the line is still passed to the model so the name and city are not lost; a lead with no URL is treated as a company name; blank lines and duplicates are removed in the UI. Page-layout differences are handled by trafilatura, which finds the main content whatever the markup; the scraper reads the homepage plus up to three internal pages chosen by URL keywords, drops lines repeated across pages, caps each page at 5,000 characters and ignores non-HTML responses. When a site cannot be read (DNS failure, timeout, bot block, JS-only or parked page) the lead falls back to Google Search grounding, and where that is unavailable (free-tier keys have no grounding quota) or finds nothing, to an `unresearched` result (nothing saved, the reason shown) instead of a guess. Every brief field except the B2B decision, its reason and the questions can be null, so missing information shows up as "Not found in sources" rather than an invented answer. Each lead is isolated: one failure (quota, bad output, database error) never affects the others, and a failed database write is logged without discarding the brief. Reliability comes from five things: temperature 0; the model sees only the cleaned site text; a prompt that says to use only what the sources show, return null otherwise, and answer "No" when the evidence is mixed or the company is consumer-facing, with a one-sentence evidence reason; page text labelled as untrusted data, which guards against prompt injection; and schema-constrained output plus pydantic validation (a required boolean, exactly three questions). This is prompt and schema strictness, not measured accuracy.

**What I would improve with more time.** Return the fetched page URLs with each brief so a salesperson can verify it (the scraper already knows them; they are not stored yet). Render JS-heavy sites with a headless browser, and find the website of a name-only lead through a search API so it gets the same evidence-based path as a URL lead. Build a small labelled set of leads to measure B2B precision and catch regressions, and add a second verification pass for borderline cases. Run batches as background jobs with a rate-limited worker pool (the scrape currently runs inside the one-at-a-time Gemini slot). Keep a history of briefs instead of overwriting, add CSV export or a CRM push, authentication, and a proper pytest suite.
