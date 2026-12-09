import sqlite3

from pathlib import Path
from contextlib import closing

from app.core.config import settings
from app.models.sales_brief import SalesBrief, SavedBrief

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


def list_saved() -> list[SavedBrief]:
    with closing(_connect()) as db:
        rows = db.execute(
            'SELECT lead, brief, updated_at FROM briefs ORDER BY updated_at DESC, rowid DESC'
        ).fetchall()
    return [
        SavedBrief(lead=lead, brief=SalesBrief.model_validate_json(brief), updated_at=updated_at)
        for lead, brief, updated_at in rows
    ]
