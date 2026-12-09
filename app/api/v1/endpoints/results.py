from fastapi import APIRouter

from app.services import storage
from app.models.sales_brief import SavedBrief

router = APIRouter(tags=['Sales Intelligence'])


@router.get('/results')
def list_results() -> list[SavedBrief]:
    """All briefs saved in sqlite.db, newest first."""
    return storage.list_saved()
