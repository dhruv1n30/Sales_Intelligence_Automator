import asyncio

from loguru import logger
from fastapi import APIRouter
from google.genai.errors import APIError

from app.services import storage
from app.services.llm import analyze_lead
from app.models.sales_brief import LeadResult, AnalyzeRequest

router = APIRouter(tags=['Sales Intelligence'])

# Caps in-flight Gemini calls across ALL requests (free tier has a low per-minute limit).
# ponytail: 1 = strictly sequential; raise it if your quota allows parallel calls.
_gemini_slots = asyncio.Semaphore(1)


async def _analyze_one(lead: str) -> LeadResult:
    async with _gemini_slots:
        try:
            brief = await analyze_lead(lead)
        except APIError as e:
            # Surfaces the Gemini error code, e.g. "429 RESOURCE_EXHAUSTED: quota exceeded".
            logger.error(f'Gemini API error for {lead!r}: {e}')
            return LeadResult(lead=lead, status='error', error=f'{e.code} {e.status}: {e.message}')
        except Exception as e:
            logger.exception(f'Brief generation failed for {lead!r}')
            return LeadResult(lead=lead, status='error', error=f'{type(e).__name__}: {e}')

    # Nothing found about the company: not a brief worth keeping, and saving it would overwrite an
    # earlier good brief for the same lead. Reported with the model's reason instead.
    if not brief.researched:
        return LeadResult(lead=lead, status='unresearched', error=brief.qualification_reason)

    # Only successful briefs are stored (errors are transient, e.g. quota). A DB failure must not
    # throw away a brief we already paid for, so it is logged and the brief is still returned.
    try:
        await asyncio.to_thread(storage.save, lead, brief)
    except Exception:
        logger.exception(f'Could not save brief for {lead!r}')
    return LeadResult(lead=lead, status='success', brief=brief)


@router.post('/analyze')
async def analyze_leads(request: AnalyzeRequest) -> list[LeadResult]:
    """Research each lead on the web, save each brief to sqlite.db, and return the results."""
    return list(await asyncio.gather(*(_analyze_one(lead) for lead in request.leads)))
