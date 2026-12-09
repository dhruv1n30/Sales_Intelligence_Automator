from fastapi import APIRouter

from app.api.v1.endpoints.leads import router as leads_router

router = APIRouter()

router.include_router(leads_router)
