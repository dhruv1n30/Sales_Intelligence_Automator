from typing import Annotated

from fastapi import Query, APIRouter

from app.services import storage
from app.models.sales_brief import ResultsPage

router = APIRouter(tags=['Sales Intelligence'])


@router.get('/results')
def list_results(
    limit: Annotated[int, Query(ge=1, le=500, description='Briefs per page.')] = 10,
    skip: Annotated[int, Query(ge=0, description='Briefs to skip.')] = 0,
    q: Annotated[str, Query(description='Search the lead, overview, product and customer text.')] = '',
    b2b: Annotated[bool | None, Query(description='true: B2B only, false: not B2B only.')] = None,
) -> ResultsPage:
    """One page of the briefs saved in sqlite.db, newest first."""
    return storage.list_saved(limit, skip, q.strip(), b2b)
