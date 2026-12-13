"""Pydantic models: request, plan, postings, LLM structured outputs and the final brief."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

SUPPORTED_COUNTRIES = {
    "at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "gb", "in", "it",
    "mx", "nl", "nz", "pl", "sg", "us", "za",
}

CURRENCY_BY_COUNTRY = {
    "at": "EUR", "au": "AUD", "be": "EUR", "br": "BRL", "ca": "CAD", "ch": "CHF",
    "de": "EUR", "es": "EUR", "fr": "EUR", "gb": "GBP", "in": "INR", "it": "EUR",
    "mx": "MXN", "nl": "EUR", "nz": "NZD", "pl": "PLN", "sg": "SGD", "us": "USD",
    "za": "ZAR",
}


# ----------------------------------------------------------------------------- request
class HiringRequest(BaseModel):
    role: str = ""
    location: str = ""
    seniority: Optional[str] = None
    work_mode: Optional[Literal["remote", "onsite", "hybrid"]] = None
    currency: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("role", "location", mode="before")
    @classmethod
    def _strip(cls, v):
        return (v or "").strip()


# ----------------------------------------------------------------------------- step 2
class ClarityAssessment(BaseModel):
    """LLM verdict on whether the request is specific enough to search."""

    is_clear: bool = Field(description="True when role AND location are specific enough to search.")
    questions: list[str] = Field(
        default_factory=list, max_length=3,
        description="1-3 short, targeted questions. Empty when is_clear is true.",
    )
    reason: str = Field(default="", description="One sentence: what is ambiguous (or why it is clear).")


# ----------------------------------------------------------------------------- step 3
class SearchPlan(BaseModel):
    title_variants: list[str] = Field(min_length=1, max_length=8, description="Job-title variants to search.")
    location: str = Field(description="Location string to pass to the jobs API (city or region).")
    country: str = Field(description="Two-letter Adzuna country code, e.g. in, us, gb.")
    max_days_old: int = Field(default=30, ge=1, le=120)
    target_postings: int = Field(default=100, ge=10, le=500)
    distance_km: Optional[int] = Field(default=None, ge=0, le=300)
    title_only: bool = True
    work_mode_hint: Optional[str] = None
    assumptions: list[str] = Field(default_factory=list, description="Assumptions made while planning.")
    rationale: str = ""

    @field_validator("country")
    @classmethod
    def _country(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in SUPPORTED_COUNTRIES:
            raise ValueError(f"country must be one of {sorted(SUPPORTED_COUNTRIES)}")
        return v

    @field_validator("title_variants")
    @classmethod
    def _variants(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for t in v:
            t = t.strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        if not out:
            raise ValueError("at least one non-empty title variant is required")
        return out


class BroadenSuggestion(BaseModel):
    extra_title_variants: list[str] = Field(default_factory=list, max_length=5)
    reasoning: str = ""


# ----------------------------------------------------------------------------- step 4
class Posting(BaseModel):
    id: str
    title: str
    company: str = ""
    location: str = ""
    description: str = ""
    created: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_predicted: bool = False
    contract_time: Optional[str] = None
    url: Optional[str] = None
    title_match: bool = True


class PostingSkills(BaseModel):
    id: str
    relevant: bool = Field(default=True, description="Is this posting really for the target role?")
    skills: list[str] = Field(default_factory=list, max_length=20,
                              description="Skills/tools/technologies explicitly named in the posting.")


class BatchSkills(BaseModel):
    items: list[PostingSkills]


# ----------------------------------------------------------------------------- step 5
Confidence = Literal["High", "Medium", "Low"]
Outlook = Literal["Favourable", "Competitive", "Hard to fill"]   # exactly the three values the spec allows


class LLMInsight(BaseModel):
    fact_id: str = Field(description="ID of the computed fact this insight interprets, e.g. F3.")
    statement: str = Field(description="One-sentence finding. Use ONLY numbers present in the facts.")


class LLMBrief(BaseModel):
    """What the LLM writes. Numbers, confidence tags, pay band and skills are filled by code."""

    summary: str = Field(description="2-3 sentences on the market for this role and location.")
    insights: list[LLMInsight] = Field(min_length=1)
    suggested_title: str = Field(description="Best job title to advertise under.", max_length=80)
    outlook: Literal["Favourable", "Competitive", "Hard to fill"]
    outlook_reason: str = Field(description="One line justifying the outlook.", max_length=300)


class Insight(BaseModel):
    statement: str
    confidence: Confidence
    evidence_postings: int
    fact_id: str


class SalaryBand(BaseModel):
    currency: str
    period: Literal["year"] = "year"
    low: int
    median: int
    high: int
    basis_postings: int


class Recommendations(BaseModel):
    suggested_title: str
    salary_band: Optional[SalaryBand] = None
    salary_note: Optional[str] = None
    top_skills: list[str]


class HiringOutlook(BaseModel):
    rating: Outlook
    reason: str
    confidence: Confidence = "Medium"   # how much evidence stands behind the rating


class RunNotes(BaseModel):
    questions_and_answers: list[dict] = Field(default_factory=list)
    postings_fetched: int = 0
    postings_analysed: int = 0
    duplicates_removed: int = 0
    search_retries: int = 0
    batches: int = 1
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_source: str = "Adzuna API"


class MarketBrief(BaseModel):
    role: str
    location: str
    generated_on: str
    summary: str
    insights: list[Insight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    metrics: dict = Field(default_factory=dict, description="Raw computed numbers every insight traces to.")
