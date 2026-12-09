async def fetch_lead_content(lead: str) -> str:
    """Resolve a lead (URL or company name) to a website and return its cleaned text.

    Should drop cookie banners, navigation, footers and repeated marketing boilerplate.
    """
    raise NotImplementedError
