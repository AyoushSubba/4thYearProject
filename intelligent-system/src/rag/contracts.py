from __future__ import annotations

import re
from typing import Literal, Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class ClaimQuery(BaseModel):
    query: str = Field(..., min_length=3)
    user_role: Literal["beneficiary", "provider"] = "beneficiary"
    rejection_code: Optional[str] = None
    hospital_type: Optional[Literal["private", "public"]] = None
    facts: dict[str, str] = Field(
	default_factory=dict,
        description="Explicitly supplied or user-confirmed facts collected during intake."
    )

    days_since_rejection: Optional[int] = Field(default=None, ge=0)  # legacy Phase 1 compatibility
    event_dates: dict[str, datetime] = Field(default_factory=dict, description="ISO datetimes keyed by v2 anchor_event")


class Citation(BaseModel):
    chunk_id: str
    source_title: str
    page_number: Optional[int] = None
    clause_id: str = "General"
    effective_date: Optional[str] = None
    status: Literal["current", "superseded"] = "current"

    @field_validator("page_number", mode="before")
    @classmethod
    def parse_page_number(cls, v: object) -> Optional[int]:
        if v is None or isinstance(v, int):
            return v
        digits = re.search(r"\d+", str(v))
        return int(digits.group()) if digits else None

    @field_validator("clause_id", mode="before")
    @classmethod
    def coerce_clause_id(cls, v: object) -> str:
        return str(v).strip() if v is not None and str(v).strip() else "General"


class RejectionExplanation(BaseModel):
    phase: Literal[
        "phase_1_plain_rag",
        "phase_2_deterministic_gate",
        "phase_3_bounded_agentic",
    ] = "phase_1_plain_rag"
    status: Literal["answered", "insufficient_context"]
    explanation: str
    suggested_next_step: str
    deadline_guidance: str = "Not specified in retrieved evidence."
    beneficiary_protection_note: str = "Not specified in retrieved evidence."
    citations: list[Citation] = Field(default_factory=list)

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, v: object) -> str:
        val = str(v or "").strip().lower()
        if val in {"answered", "success", "ok", "valid"}:
            return "answered"
        if "insufficient" in val or val in {"abstain", "not_found", "error"}:
            return "insufficient_context"
        return val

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
