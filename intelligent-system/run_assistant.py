from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from src.intake.terminal import run_intake
from src.rag.workflow_phase3 import Phase3RAGWorkflow


def to_jsonable(value: Any) -> Any:
    """Convert Python objects into JSON-safe data."""

    if hasattr(value, "model_dump"):
        return to_jsonable(value.model_dump())

    if hasattr(value, "dict"):
        return to_jsonable(value.dict())

    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, dict):
        return {
            str(key): to_jsonable(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]

    if isinstance(value, (str, int, float, bool)) or value is None:
        return value

    return str(value)


def print_json(title: str, value: Any) -> None:
    print("\n" + "=" * 64)
    print(title.center(64))
    print("=" * 64)

    print(
        json.dumps(
            to_jsonable(value),
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )


def main() -> None:
    print("\n" + "=" * 64)
    print("       AB PM-JAY CLAIM & GRIEVANCE ASSISTANT")
    print("=" * 64)

    print("Please answer the intake questions accurately.")
    print("The system will retrieve policy evidence and apply verified rules.")
    print("\nStarting intake...\n")

    # Step 1: Collect beneficiary/provider information.
    claim_query = run_intake()

    # Step 2: Run Phase 3 workflow.
    print("\n" + "=" * 64)
    print("       RUNNING PHASE 3 RAG WORKFLOW")
    print("=" * 64)

    print("Please wait while the system retrieves and validates policy evidence...")

    workflow = Phase3RAGWorkflow()

    response, trace, evidence = workflow.run_with_evidence(claim_query)

    # Step 3: Print the actual system response.
    print_json("SYSTEM RESPONSE", response)

    # Step 4: Print retrieved policy evidence.
    if evidence:
        print_json("RETRIEVED EVIDENCE", evidence)
    else:
        print("\nNo evidence chunks were returned.")

    # Step 5: Print execution trace.
    print_json("EXECUTION TRACE", trace)

    print("\n" + "=" * 64)
    print("                 RUN COMPLETED")
    print("=" * 64)

    print(
        "Review the citations and rule-validation status "
        "before relying on the result."
    )


if __name__ == "__main__":
    main()