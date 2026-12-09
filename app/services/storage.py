import sqlite3

from pathlib import Path
from contextlib import closing

from app.core.config import settings
from app.models.sales_brief import SalesBrief, SavedBrief, ResultsPage

# One row per lead; re-analyzing a lead overwrites its brief.
# ponytail: brief is a JSON blob (query with json_extract(brief, '$.is_b2b_lead')). Add real
# columns or a history table when a CRM needs to filter/trend on them.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS briefs (
    lead       TEXT PRIMARY KEY,
    brief      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def _connect() -> sqlite3.Connection:
    # New connection per call: sqlite3 connections are bound to the thread that made them.
    return sqlite3.connect(settings.DB_PATH)


def init_db() -> None:
    """Create sqlite.db and the briefs table if they do not exist yet (safe to call every start)."""
    Path(settings.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with closing(_connect()) as db:
        db.execute(_SCHEMA)


def save(lead: str, brief: SalesBrief) -> None:
    with closing(_connect()) as db, db:  # `with db` commits (or rolls back)
        db.execute(
            'INSERT INTO briefs (lead, brief) VALUES (?, ?) '
            'ON CONFLICT(lead) DO UPDATE SET brief = excluded.brief, updated_at = CURRENT_TIMESTAMP',
            (lead, brief.model_dump_json()),
        )


# Text the search box looks in: the lead as typed plus the three descriptive fields.
_SEARCH_TEXT = (
    "lower(lead || ' ' || coalesce(json_extract(brief, '$.company_overview'), '')"
    " || ' ' || coalesce(json_extract(brief, '$.core_product_or_service'), '')"
    " || ' ' || coalesce(json_extract(brief, '$.target_customer'), ''))"
)


def list_saved(limit: int, skip: int, q: str = '', b2b: bool | None = None) -> ResultsPage:
    """One page of briefs, newest first, optionally narrowed by a search text and a B2B verdict."""
    where, args = [], []
    if q:
        where.append(f'instr({_SEARCH_TEXT}, ?) > 0')  # instr, not LIKE: '%' and '_' stay literal
        args.append(q.lower())
    if b2b is not None:
        where.append("json_extract(brief, '$.is_b2b_lead') = ?")  # JSON true/false come back as 1/0
        args.append(int(b2b))
    clause = f'WHERE {" AND ".join(where)}' if where else ''
    with closing(_connect()) as db:
        total = db.execute(f'SELECT COUNT(*) FROM briefs {clause}', args).fetchone()[0]
        rows = db.execute(
            f'SELECT lead, brief, updated_at FROM briefs {clause} '
            'ORDER BY updated_at DESC, rowid DESC LIMIT ? OFFSET ?',
            [*args, limit, skip],  # SQL's own keyword is still OFFSET
        ).fetchall()
        saved, n_b2b = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(json_extract(brief, '$.is_b2b_lead')), 0) FROM briefs"
        ).fetchone()
    return ResultsPage(
        items=[
            SavedBrief(lead=lead, brief=SalesBrief.model_validate_json(brief), updated_at=updated_at)
            for lead, brief, updated_at in rows
        ],
        total=total,
        saved=saved,
        b2b=n_b2b,
    )
