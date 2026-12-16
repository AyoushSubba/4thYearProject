from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from typing import Any

from dotenv import load_dotenv
from openai import BadRequestError, InternalServerError, OpenAI, RateLimitError

from src.rag.contracts import ClaimQuery, Citation, RejectionExplanation

load_dotenv(override=True)

MAX_CHUNK_CHARS = 900


class LLMClient(ABC):
    model_name: str

    @abstractmethod
    def generate(
        self, claim_query: ClaimQuery, chunks: list[dict[str, Any]]
    ) -> tuple[RejectionExplanation, dict[str, int]]:
        """Generate a structured explanation and return token usage."""


class OpenAICompatibleLLM(LLMClient):
    def __init__(self) -> None:
        self.base_url = os.getenv(
            "LLM_BASE_URL",
            "https://api.groq.com/openai/v1",
        )
        self.model_name = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")

        if "groq.com" in self.base_url and os.getenv("GROQ_API_KEY"):
            self.api_key = os.getenv("GROQ_API_KEY", "")
        elif "generativelanguage.googleapis.com" in self.base_url and os.getenv("GEMINI_API_KEY"):
            self.api_key = os.getenv("GEMINI_API_KEY", "")
        else:
            self.api_key = (
                os.getenv("LLM_API_KEY")
                or os.getenv("GROQ_API_KEY")
                or os.getenv("GEMINI_API_KEY")
                or ""
            )

        if not self.api_key:
            raise ValueError("No matching API key found in .env or environment.")

    def generate(
        self, claim_query: ClaimQuery, chunks: list[dict[str, Any]]
    ) -> tuple[RejectionExplanation, dict[str, int]]:
        client = OpenAI(base_url=self.base_url, api_key=self.api_key)
        evidence = "\n\n".join(
            f"[{c['chunk_id']} | {c['source_title']} | p.{c.get('page_number')} | "
            f"{c.get('clause_id')} | date={c.get('effective_date')} | status={c.get('status')}]\n"
            f"{c['content'][:MAX_CHUNK_CHARS]}"
            for c in chunks
        )

        system_prompt = (
            "You are an AB-PMJAY Claim Rejection & Grievance Assistant. "
            "Answer ONLY using the retrieved evidence below. Never invent appeal rights or deadlines. "
            "A beneficiary must never be told to use a provider-only claim appeal. Distinguish beneficiary grievance from provider claim appeal. "
            "If evidence is missing or ambiguous, set status='insufficient_context' and explain what is needed. "
            "Return valid JSON matching keys: status ('answered' or 'insufficient_context'), explanation, "
            "suggested_next_step, deadline_guidance, beneficiary_protection_note, citations "
            "(list of {chunk_id, source_title, page_number (integer), clause_id, effective_date, status})."
        )
        user_prompt = (
            f"Role: {claim_query.user_role}\n"
            f"Rejection code: {claim_query.rejection_code}\n"
            f"Hospital type: {claim_query.hospital_type}\n"
            f"Days since rejection (legacy only): {claim_query.days_since_rejection}\n"
            f"Known event dates: {claim_query.event_dates}\n"
            f"Question: {claim_query.query}\n\n"
            f"Evidence:\n{evidence or 'NONE'}"
        )

        resp = None
        use_json_mode = True
        for attempt in range(4):
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.0,
                }
                if use_json_mode:
                    kwargs["response_format"] = {"type": "json_object"}
                resp = client.chat.completions.create(**kwargs)
                break
            except BadRequestError as exc:
                if "json" in str(exc).lower() and use_json_mode and attempt < 3:
                    use_json_mode = False
                    continue
                raise
            except (InternalServerError, RateLimitError):
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))

        if resp is None:
            raise RuntimeError("LLM call failed after retries.")

        raw = (resp.choices[0].message.content or "{}").strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.startswith("json"):
                raw = raw[4:].strip()

        data = json.loads(raw)
        usage = {
            "prompt_tokens": getattr(resp.usage, "prompt_tokens", 0) or 0,
            "completion_tokens": getattr(resp.usage, "completion_tokens", 0) or 0,
            "total_tokens": getattr(resp.usage, "total_tokens", 0) or 0,
        }
        return RejectionExplanation(**data), usage


class OfflineFallbackLLM(LLMClient):
    def __init__(self) -> None:
        self.model_name = "offline-fallback"

    def generate(
        self, claim_query: ClaimQuery, chunks: list[dict[str, Any]]
    ) -> tuple[RejectionExplanation, dict[str, int]]:
        if not chunks:
            return (
                RejectionExplanation(
                    status="insufficient_context",
                    explanation="No matching policy clauses were retrieved for this query.",
                    suggested_next_step="Ask the hospital PMAM for the exact rejection code or call 14555.",
                    deadline_guidance="Cannot determine deadline without matching policy evidence.",
                    beneficiary_protection_note="Empanelled hospitals cannot charge eligible beneficiaries for covered packages.",
                    citations=[],
                ),
                {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            )

        top = chunks[0]
        citations = [
            Citation(
                chunk_id=c["chunk_id"],
                source_title=c["source_title"],
                page_number=c.get("page_number"),
                clause_id=c.get("clause_id", "General"),
                effective_date=c.get("effective_date"),
                status=c.get("status", "current"),
            )
            for c in chunks
        ]
        return (
            RejectionExplanation(
                status="answered",
                explanation=f"From {top['source_title']} (p.{top.get('page_number')}): {top['content'][:400]}",
                suggested_next_step="Coordinate with the hospital PMAM/MEDCO or escalate via 14555 / CGRMS if cash is demanded.",
                deadline_guidance="Check the exact timeline in the cited clause.",
                beneficiary_protection_note="Beneficiary liability is zero for covered AB-PMJAY packages.",
                citations=citations,
            ),
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )


def build_llm() -> LLMClient:
    if os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"):
        return OpenAICompatibleLLM()
    return OfflineFallbackLLM()