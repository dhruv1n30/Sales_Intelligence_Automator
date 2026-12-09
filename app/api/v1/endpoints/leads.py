from fastapi import APIRouter, HTTPException

from app.models.sales_brief import LeadResult, AnalyzeRequest

router = APIRouter(tags=['Sales Intelligence'])


@router.post('/analyze')
async def analyze_leads(request: AnalyzeRequest) -> list[LeadResult]:
    """Research each lead on the web and return a structured sales brief per lead."""
    raise HTTPException(status_code=501, detail='Not implemented yet.')
