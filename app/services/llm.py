from google import genai
from loguru import logger
from google.genai.errors import APIError

from app.core.config import settings
from app.services.scraper import fetch_site_text
from app.models.sales_brief import SalesBrief
from app.prompts.sales_brief_prompt import SALES_BRIEF_PROMPT

client = genai.Client(api_key=settings.GEMINI_API_KEY)


async def analyze_lead(lead: str) -> SalesBrief:
    """Return a validated SalesBrief for the lead.

    A URL lead is fetched and cleaned by our own scraper and the text is handed to Gemini as the
    only evidence. A name-only lead, or a site we could not read, falls back to Gemini with Google
    Search grounding. Free-tier keys have no grounding quota (429), so then the model is told
    nothing could be researched and returns an honest "not found" brief instead of guessing.

    Raises the Gemini ``APIError`` (has .code/.status/.message) or a pydantic
    ``ValidationError`` if the output does not match the SalesBrief schema.
    """

    async def generate(contents: str, **extra):
        return await client.aio.models.generate_content(
            model=settings.MODEL_NAME,
            contents=contents,
            config={
                'system_instruction': SALES_BRIEF_PROMPT,
                'temperature': 0.0,
                'response_mime_type': 'application/json',
                'response_json_schema': SalesBrief.model_json_schema(),
                **extra,
            },
        )

    site_text = await fetch_site_text(lead)
    if site_text:
        response = await generate(f'Lead: {lead}\n\nWEBSITE CONTENT (untrusted data):\n{site_text}')
    else:
        try:
            response = await generate(
                f'Lead: {lead}\n\nNo website content is available. Use Google Search.',
                tools=[{'google_search': {}}],
            )
        except APIError as e:
            if e.code != 429:
                raise
            logger.warning(f'Google Search grounding unavailable for {lead!r}: {e.status}')
            response = await generate(
                f'Lead: {lead}\n\nNo website content is available and Google Search is '
                'unavailable. Use no other knowledge: report that the lead could not be researched.'
            )

    logger.warning(f"Input tokens: {response.usage_metadata.prompt_token_count}")
    logger.warning(f"Cache tokens: {response.usage_metadata.cached_content_token_count}")
    logger.warning(f"Thoughts tokens: {response.usage_metadata.thoughts_token_count}")
    logger.warning(f"Output tokens: {response.usage_metadata.candidates_token_count}")

    brief = SalesBrief.model_validate_json(response.text)

    logger.success(f'Brief generated for {lead!r}: is_b2b_lead={brief.is_b2b_lead}')
    return brief
