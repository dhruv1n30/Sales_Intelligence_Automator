from google import genai
from loguru import logger

from app.core.config import settings
from app.models.sales_brief import SalesBrief
from app.prompts.sales_brief_prompt import SALES_BRIEF_PROMPT

client = genai.Client(api_key=settings.GEMINI_API_KEY)


async def analyze_lead(lead: str) -> SalesBrief:
    """Let Gemini research the lead with Google Search and return a validated SalesBrief.

    Raises the Gemini ``APIError`` (has .code/.status/.message) or a pydantic
    ``ValidationError`` if the output does not match the SalesBrief schema.
    """
    response = await client.aio.models.generate_content(
        model=settings.MODEL_NAME,
        contents=f'Lead: {lead}',
        config={
            'system_instruction': SALES_BRIEF_PROMPT,
            'tools': [{'google_search': {}}],
            'temperature': 0.0,
            'response_mime_type': 'application/json',
            'response_json_schema': SalesBrief.model_json_schema(),
        },
    )

    logger.warning(f"Input tokens: {response.usage_metadata.prompt_token_count}")
    logger.warning(f"Cache tokens: {response.usage_metadata.cached_content_token_count}")
    logger.warning(f"Thoughts tokens: {response.usage_metadata.thoughts_token_count}")
    logger.warning(f"Output tokens: {response.usage_metadata.candidates_token_count}")

    brief = SalesBrief.model_validate_json(response.text)

    logger.success(f'Brief generated for {lead!r}: is_b2b_lead={brief.is_b2b_lead}')
    return brief
