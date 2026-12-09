from fastapi import APIRouter

from app.api.v1.endpoints.leads import router as leads_router
from app.api.v1.endpoints.results import router as results_router

router = APIRouter()

router.include_router(leads_router)
router.include_router(results_router)
