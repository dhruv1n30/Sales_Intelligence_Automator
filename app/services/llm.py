from app.models.sales_brief import SalesBrief


async def analyze_lead(lead: str, content: str) -> SalesBrief | None:
    """Send the cleaned website content to the LLM and return a validated SalesBrief.

    Returns None if the model output fails schema validation.
    """
    raise NotImplementedError
