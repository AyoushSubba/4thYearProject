from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field,field_validator


class ClaimQuery(BaseModel):
    query: str = Field(..., min_length=3)
    user_role: Literal["beneficiary", "assistor"] = "beneficiary"
    rejection_code: Optional[str] = None
    hospital_type: Optional[Literal["private", "public"]] = None
    days_since_rejection: Optional[int] = Field(default=None, ge=0)


class Citation(BaseModel):
    chunk_id: str
    source_title: str
    page_number: Optional[int] = None
    clause_id: str
    effective_date: Optional[str] = None
    status: Literal["current", "superseded"]


class RejectionExplanation(BaseModel):
    phase: Literal["phase_1_plain_rag"] = "phase_1_plain_rag"
    status: Literal["answered", "insufficient_context"]
    explanation: str
    suggested_next_step: str
    deadline_guidance: str = "Not specified in retrieved evidence."
    beneficiary_protection_note: str = "Not specified in retrieved evidence."
    citations: list[Citation] = Field(default_factory=list)

    @field_validator("deadline_guidance", "beneficiary_protection_note", mode="before")
    @classmethod
    def coerce_none_to_default(cls, v: object) -> str:
        if v is None or (isinstance(v, str) and not v.strip()):
            return "Not specified in retrieved evidence."
        return str(v)

class TraceRecord(BaseModel):
    query: str
    retrieved_chunk_ids: list[str]
    model_name: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int