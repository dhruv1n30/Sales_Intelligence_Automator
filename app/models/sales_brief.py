from typing import Literal

from pydantic import Field, BaseModel


class AnalyzeRequest(BaseModel):
    leads: list[str] = Field(
        min_length=1, description='Website URLs or company names, one lead per entry.'
    )


class SalesBrief(BaseModel):
    company_overview: str | None = Field(None, description='What the company does.')
    core_product_or_service: str | None = Field(
        None, description='The main product or service the company sells.'
    )
    target_customer: str | None = Field(
        None, description='Who the company sells to (homeowners, businesses, ...).'
    )
    is_b2b_lead: bool = Field(
        description='True only if the sources show the company sells to other businesses.'
    )
    qualification_reason: str = Field(
        description='One sentence of evidence behind the B2B decision.'
    )
    sales_questions: list[str] = Field(
        min_length=3,
        max_length=3,
        description='Exactly three specific discovery questions for a sales rep.',
    )

    @property
    def researched(self) -> bool:
        """False when nothing about the company was found (all three descriptive fields empty)."""
        # A property, not a field, so it is not part of the schema the LLM must fill in.
        return any((self.company_overview, self.core_product_or_service, self.target_customer))


class SavedBrief(BaseModel):
    lead: str
    brief: SalesBrief
    updated_at: str = Field(description='UTC time the brief was saved, YYYY-MM-DD HH:MM:SS.')


class ResultsPage(BaseModel):
    items: list[SavedBrief]
    total: int = Field(description='Briefs matching the q and b2b filters: what the pages split up.')
    saved: int = Field(description='All saved briefs, ignoring the filters.')
    b2b: int = Field(description='Saved briefs that are B2B leads, ignoring the filters.')


class LeadResult(BaseModel):
    lead: str
    # 'unresearched': the lead was analysed but nothing about the company was found. No brief is
    # returned or saved; `error` holds the model's reason. 'error' is a failure worth retrying.
    status: Literal['success', 'unresearched', 'error']
    brief: SalesBrief | None = None
    error: str | None = None
