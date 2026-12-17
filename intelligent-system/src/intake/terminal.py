from __future__ import annotations
from dateutil import parser
import re
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from src.rag.contracts import ClaimQuery


UNKNOWN = "unknown"


# ---------------------------------------------------------
# 1. INPUT HELPERS
# ---------------------------------------------------------

def ask_text(prompt: str) -> str:
    while True:
        answer = input(f"\n{prompt}\n> ").strip()

        if len(answer) >= 3:
            return answer

        print("Please provide a little more detail.")


def ask_choice(
    prompt: str,
    options: list[tuple[str, str]],
) -> str:

    print(f"\n{prompt}")

    for index, (_, label) in enumerate(options, start=1):
        print(f"  {index}. {label}")

    while True:
        answer = input("Enter option number: ").strip()

        if answer.isdigit():
            index = int(answer)

            if 1 <= index <= len(options):
                return options[index - 1][0]

        print("Invalid selection. Please choose a listed number.")


def ask_yes_no_unknown(prompt: str) -> str:
    return ask_choice(
        prompt,
        [
            ("yes", "Yes"),
            ("no", "No"),
            (UNKNOWN, "I am not sure"),
        ],
    )


def ask_date(prompt: str) -> str:
    print(f"\n{prompt}")
    print("Enter date as YYYY-MM-DD, or type 'unknown'.")

    while True:
        answer = input("> ").strip()

        if answer.lower() in {
            "unknown", "not sure", "na", "n/a"
        }:
            return UNKNOWN

        try:
            return date.fromisoformat(answer).isoformat()
        except ValueError:
            print("Invalid date. Example: 2026-12-17")


# ---------------------------------------------------------
# DATE EXTRACTION AND CONFIRMATION
# ---------------------------------------------------------

DATE_PATTERNS = [
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b",
    r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}\b",
]


def extract_explicit_dates(query: str) -> list[str]:
    """Extract dates only when the year is explicitly provided."""

    results = []

    for pattern in DATE_PATTERNS:
        for match in re.finditer(pattern, query, re.IGNORECASE):
            try:
                parsed = parser.parse(
                    match.group(),
                    dayfirst=True,
                    fuzzy=False,
                )
                normalized = parsed.date().isoformat()

                if normalized not in results:
                    results.append(normalized)

            except (ValueError, OverflowError):
                continue

    return results

# ---------------------------------------------------------
# DATE EVENT IDENTIFICATION
# ---------------------------------------------------------

DATE_EVENT_PATTERNS = {
    "discharge_date": [
        r"\bdischarged\s+(?:on|at)\b",
        r"\bdischarge\s+date\b",
        r"\bdate\s+of\s+discharge\b",
        r"\bpatient\s+was\s+discharged\b",
    ],

    "grievance_registration_date": [
        r"\bgrievance\s+(?:was\s+)?(?:registered|lodged|filed|raised)\s+(?:on|at)\b",
        r"\b(?:registered|lodged|filed|raised)\s+the\s+grievance\s+(?:on|at)\b",
    ],

    "rejection_intimation_date": [
        r"\brejection\s+(?:was\s+)?(?:communicated|intimated|received)\s+(?:on|at)\b",
        r"\bclaim\s+rejection\s+(?:was\s+)?(?:communicated|intimated|received)\s+(?:on|at)\b",
        r"\brejection\s+intimation\s+date\b",
    ],

    "incident_date": [
        r"\b(?:demanded|asked\s+for|charged|denied|refused|occurred|happened)\b",
        r"\b(?:money|cash|treatment|service)\s+(?:was\s+)?(?:demanded|denied|refused)\b",
    ],
}


DATE_EVENT_LABELS = {
    "incident_date": "incident date",
    "discharge_date": "discharge date",
    "grievance_registration_date": "grievance registration date",
    "rejection_intimation_date": "claim rejection intimation date",
}


def identify_date_event(
    query: str,
    date_value: str,
    issue: str | None = None,
) -> str | None:
    """
    Identify the event associated with a date.

    Returns None when the event cannot be identified confidently.
    """

    dates = extract_explicit_dates(query)

    if len(dates) != 1 or date_value not in dates:
        return None

    text = query.lower()

    # Explicit discharge wording takes priority.
    for pattern in DATE_EVENT_PATTERNS["discharge_date"]:
        if re.search(pattern, text):
            return "discharge_date"

    # Explicit grievance registration wording.
    for pattern in DATE_EVENT_PATTERNS["grievance_registration_date"]:
        if re.search(pattern, text):
            return "grievance_registration_date"

    # Explicit rejection communication wording.
    for pattern in DATE_EVENT_PATTERNS["rejection_intimation_date"]:
        if re.search(pattern, text):
            return "rejection_intimation_date"

    # Incident date for beneficiary complaints.
    if issue in {"extra_money_demand", "treatment_denied"}:
        for pattern in DATE_EVENT_PATTERNS["incident_date"]:
            if re.search(pattern, text):
                return "incident_date"

    return None


def extract_confirmed_event_date(
    query: str,
    issue: str | None = None,
) -> dict[str, str]:

    dates = extract_explicit_dates(query)

    if len(dates) != 1:
        if len(dates) > 1:
            print(
                "\nI detected multiple dates in your description. "
                "Please provide the relevant dates separately."
            )
        return {}

    date_value = dates[0]

    event = identify_date_event(
        query=query,
        date_value=date_value,
        issue=issue,
    )

    if event is None:
        print(
            "\nI detected a date, but could not confidently "
            "identify which event it belongs to."
        )
        return {}

    confirmed = confirm_extracted_date(
        date_value=date_value,
        event_label=DATE_EVENT_LABELS[event],
    )

    return {event: confirmed}
def confirm_extracted_date(
    date_value: str,
    event_label: str,
) -> str:

    print(f"\nI detected a possible {event_label}: {date_value}")

    answer = ask_yes_no_unknown(
        f"Is {date_value} the correct {event_label}?"
    )

    if answer == "yes":
        return date_value

    if answer == UNKNOWN:
        return UNKNOWN

    return ask_date(
        f"Please enter the correct {event_label}."
    )
# ---------------------------------------------------------
# 2. ISSUE DETECTION
# ---------------------------------------------------------

ISSUE_PATTERNS = {
    "extra_money_demand": [
        r"\bextra money\b",
        r"\badditional money\b",
        r"\bdemanded cash\b",
        r"\basked for cash\b",
        r"\bcharged extra\b",
        r"\bout.of.pocket\b",
        r"\bmoney demanded\b",
        r"\bpay extra\b",
    ],

    "treatment_denied": [
        r"\btreatment denied\b",
        r"\bdenied treatment\b",
        r"\brefused treatment\b",
        r"\brefused to treat\b",
        r"\bnot providing treatment\b",
    ],

    "claim_rejected": [
        r"\bclaim rejected\b",
        r"\brejected claim\b",
        r"\bclaim was rejected\b",
        r"\brejection of claim\b",
        r"\bclaim rejection\b",
    ],

    "claim_underpaid": [
        r"\bunderpaid\b",
        r"\bshort payment\b",
        r"\bless payment\b",
        r"\bpartial payment\b",
        r"\bpayment was less\b",
    ],

    "claim_pending": [
        r"\bclaim pending\b",
        r"\bpending claim\b",
        r"\bclaim is pending\b",
        r"\bawaiting claim decision\b",
    ],

    "preauthorization": [
        r"\bpre.authorization\b",
        r"\bpreauth\b",
        r"\bpre auth\b",
    ],
}


ISSUE_LABELS = {
    "extra_money_demand": "Hospital demanded additional money",
    "treatment_denied": "Hospital denied treatment",
    "claim_related": "Question about a rejected or delayed claim",
    "claim_rejected": "Claim rejected",
    "claim_underpaid": "Claim underpaid",
    "claim_pending": "Claim decision is pending",
    "preauthorization": "Preauthorization issue",
    "other": "Another problem",
}


def detect_issue(query: str, role: str) -> str | None:
    """
    Detect a likely issue from the user's description.

    Returns a candidate issue, not a confirmed fact.
    """

    text = query.lower()

    detected = []

    for issue, patterns in ISSUE_PATTERNS.items():
        if any(re.search(pattern, text) for pattern in patterns):
            detected.append(issue)

    # Do not guess if multiple different issues are detected.
    if len(detected) != 1:
        return None

    issue = detected[0]

    if role == "beneficiary":

        if issue in {
            "claim_rejected",
            "claim_underpaid",
            "claim_pending",
        }:
            return "claim_related"

        if issue in {
            "extra_money_demand",
            "treatment_denied",
        }:
            return issue

        return None

    if role == "provider":
        return issue

    return None


# ---------------------------------------------------------
# 3. INCIDENT TIMING DETECTION
# ---------------------------------------------------------

TIMING_PATTERNS = {
    "before_discharge": [
        r"\bbefore discharge\b",
        r"\bbefore the discharge\b",
        r"\bprior to discharge\b",
        r"\bpre[- ]discharge\b",
    ],

    "at_discharge": [
        r"\bat discharge\b",
        r"\bat the time of discharge\b",
        r"\bduring discharge\b",
    ],

    "after_discharge": [
        r"\bafter discharge\b",
        r"\bafter the discharge\b",
        r"\bpost[- ]discharge\b",
        r"\bfollowing discharge\b",
    ],
}


TIMING_LABELS = {
    "before_discharge": "The incident happened before discharge",
    "at_discharge": "The incident happened at discharge",
    "after_discharge": "The incident happened after discharge",
}


def detect_incident_timing(query: str) -> str | None:
    """
    Detect explicitly mentioned incident timing.

    Returns None if:
    - No timing is detected.
    - Multiple different timing categories are detected.
    """

    text = query.lower()

    detected = []

    for timing, patterns in TIMING_PATTERNS.items():
        if any(re.search(pattern, text) for pattern in patterns):
            detected.append(timing)

    if len(detected) != 1:
        return None

    return detected[0]


def confirm_detected_timing(query: str) -> str | None:
    """
    Ask the user to confirm detected timing.

    Returns:
        Detected timing if confirmed.
        UNKNOWN if the user is unsure.
        None if rejected or not detected.
    """

    timing = detect_incident_timing(query)

    if timing is None:
        return None

    print("\nI also detected this information:")
    print(f"  {TIMING_LABELS[timing]}")

    answer = ask_yes_no_unknown(
        "Is this timing correct?"
    )

    if answer == "yes":
        return timing

    if answer == UNKNOWN:
        return UNKNOWN

    return None


# ---------------------------------------------------------
# 4. ISSUE CONFIRMATION
# ---------------------------------------------------------

def confirm_detected_issue(issue: str) -> bool:

    label = ISSUE_LABELS.get(issue, issue)

    print("\nI understood that your main issue is:")
    print(f"  {label}")

    return ask_yes_no_unknown(
        "Is my understanding correct?"
    ) == "yes"


def collect_issue(role: str, query: str) -> str:

    detected_issue = detect_issue(query, role)

    if detected_issue:
        confirmed = confirm_detected_issue(detected_issue)

        if confirmed:
            return detected_issue

        print(
            "\nThank you for correcting me. "
            "Please select the correct issue."
        )

    if role == "beneficiary":
        options = [
            ("treatment_denied", "Hospital denied treatment"),
            ("extra_money_demand", "Hospital demanded additional money"),
            ("claim_related", "Question about a rejected or delayed claim"),
            ("other", "Another problem"),
        ]

    else:
        options = [
            ("claim_rejected", "Claim rejected"),
            ("claim_underpaid", "Claim underpaid"),
            ("claim_pending", "Claim decision is pending"),
            ("preauthorization", "Preauthorization issue"),
            ("other", "Another problem"),
        ]

    return ask_choice("What is your main problem?", options)


# ---------------------------------------------------------
# 5. GRIEVANCE INFORMATION
# ---------------------------------------------------------

def collect_grievance_facts(
    facts: dict[str, str],
    role: str,
) -> None:

    facts["grievance_registered"] = ask_yes_no_unknown(
        "Have you already registered a grievance?"
    )

    if facts["grievance_registered"] != "yes":
        return

    if "grievance_registration_date" not in facts:
        facts["grievance_registration_date"] = ask_date(
            "When did you register the grievance?"
        )

    if role == "beneficiary":

        authorities = [
            ("DGNO", "District Grievance Nodal Officer (DGNO)"),
            ("DGRC", "District Grievance Redressal Committee (DGRC)"),
            ("SGRC", "State Grievance Redressal Committee (SGRC)"),
            ("other", "Another authority"),
            (UNKNOWN, "I am not sure"),
        ]

    else:

        authorities = [
            ("insurer", "Insurer"),
            ("DGC", "District Grievance Committee (DGC)"),
            ("SGC", "State Grievance Committee (SGC)"),
            ("DGNO", "District Grievance Nodal Officer (DGNO)"),
            ("DGRC", "District Grievance Redressal Committee (DGRC)"),
            ("SGRC", "State Grievance Redressal Committee (SGRC)"),
            ("other", "Another authority"),
            (UNKNOWN, "I am not sure"),
        ]

    facts["grievance_authority"] = ask_choice(
        "With which authority did you register the grievance?",
        authorities,
    )

    facts["decision_received"] = ask_yes_no_unknown(
        "Have you received a decision on this grievance?"
    )

    if facts["decision_received"] == "yes":

        facts["decision_date"] = ask_date(
            "When did you receive the decision?"
        )

        facts["decision_authority"] = ask_choice(
            "Which authority issued the decision?",
            authorities,
        )


# ---------------------------------------------------------
# 6. BENEFICIARY FACTS
# ---------------------------------------------------------

def collect_beneficiary_facts(
    facts: dict[str, str],
) -> None:

    issue = facts["issue"]

    if issue in {
        "treatment_denied",
        "extra_money_demand",
    }:

        facts["hospital_status"] = ask_choice(
            "Was the hospital empanelled under AB-PMJAY?",
            [
                ("yes", "Yes"),
                ("no", "No"),
                (UNKNOWN, "I am not sure"),
            ],
        )

        # Ask only if timing was not already extracted
        # and confirmed from the initial description.
        if "incident_timing" not in facts:

            facts["incident_timing"] = ask_choice(
                "When did this incident happen?",
                [
                    ("before_discharge", "Before discharge"),
                    ("at_discharge", "At discharge"),
                    ("after_discharge", "After discharge"),
                    (UNKNOWN, "I am not sure"),
                ],
            )

        if "discharge_date" not in facts:
            facts["discharge_date"] = ask_date(
                "What was the patient's discharge date?"
            )

    elif issue == "claim_related":

        facts["claim_status"] = ask_choice(
            "What is the current claim status, if known?",
            [
                ("rejected", "Rejected"),
                ("pending", "Pending"),
                ("underpaid", "Payment was less than expected"),
                (UNKNOWN, "I am not sure"),
            ],
        )

    collect_grievance_facts(facts, "beneficiary")


# ---------------------------------------------------------
# 7. PROVIDER FACTS
# ---------------------------------------------------------

def collect_provider_facts(
    facts: dict[str, str],
) -> None:

    issue = facts["issue"]

    if issue == "claim_rejected":

        facts["claim_status"] = "rejected"

        if "rejection_intimation_date" not in facts:
            facts["rejection_intimation_date"] = ask_date(
                "When was the claim rejection communicated?"
            )

    elif issue == "claim_underpaid":

        facts["claim_status"] = "underpaid"

    elif issue == "claim_pending":

        facts["claim_status"] = "pending"

    if issue in {
        "claim_rejected",
        "claim_underpaid",
        "claim_pending",
    }:

        facts["claim_submission_mode"] = ask_choice(
            "How was the claim submitted?",
            [
                ("online", "Online"),
                ("offline", "Offline / physical process"),
                (UNKNOWN, "I am not sure"),
            ],
        )

        if "discharge_date" not in facts:
            facts["discharge_date"] = ask_date(
                "What was the beneficiary's discharge date?"
            )

    elif issue == "preauthorization":

        facts["preauth_status"] = ask_choice(
            "What is the current preauthorization status?",
            [
                ("submitted", "Submitted and awaiting response"),
                ("rejected", "Rejected"),
                ("approved", "Approved"),
                (UNKNOWN, "I am not sure"),
            ],
        )

    collect_grievance_facts(facts, "provider")



def build_event_dates(
    facts: dict[str, str],
    role: str,
) -> dict[str, datetime]:
    """Map confirmed intake dates to the exact deterministic-rule anchors.

    Intake currently collects dates without times. They are represented at
    midnight IST for calendar-date handling. Phase 3 must not calculate
    hour-based deadlines from these date-only timestamps.
    """

    event_dates: dict[str, datetime] = {}
    india_tz = ZoneInfo("Asia/Kolkata")

    def add_date(fact_name: str, anchor_name: str) -> None:
        value = facts.get(fact_name)

        if not value or value == UNKNOWN:
            return

        try:
            parsed_date = date.fromisoformat(value)
            event_dates[anchor_name] = datetime.combine(
                parsed_date,
                time.min,
                tzinfo=india_tz,
            )
        except (TypeError, ValueError):
            print(f"Warning: Invalid date for {fact_name}: {value}")

    # Grievance deadlines start from grievance registration.
    if facts.get("grievance_registered") == "yes":
        add_date("grievance_registration_date", "grievance_registered")

    if role == "provider":
        # Provider's rejection appeal clock starts when rejection is intimated.
        if facts.get("claim_status") == "rejected":
            add_date("rejection_intimation_date", "claim_rejection_intimated")

        # Provider document-upload rules use discharge as their anchor.
        add_date("discharge_date", "discharge")

    # A committee decision date is mapped only when its authority is known.
    if facts.get("decision_received") == "yes":
        authority_anchor_map = {
            "DGNO": "dgno_decision",
            "DGRC": "dgrc_decision",
            "SGRC": "sgrc_decision",
            "DGC": "dgc_decision",
        }
        anchor = authority_anchor_map.get(facts.get("decision_authority", ""))
        if anchor:
            add_date("decision_date", anchor)

    return event_dates

# ---------------------------------------------------------
# 8. MAIN INTAKE WORKFLOW
# ---------------------------------------------------------

def run_intake() -> ClaimQuery:

    print("\n" + "=" * 60)
    print("       AB-PMJAY CLAIM & GRIEVANCE ASSISTANT")
    print("                  FACT INTAKE")
    print("=" * 60)

    query = ask_text(
        "Please describe your AB-PMJAY problem in your own words."
    )

    role = ask_choice(
        "Are you asking as a:",
        [
            ("beneficiary", "Beneficiary / Patient"),
            ("provider", "Hospital / Healthcare Provider"),
        ],
    )

    facts: dict[str, str] = {}

    print("\nLet's identify your issue.")

    # Step 1: Detect and confirm the issue.
    facts["issue"] = collect_issue(role, query)

    # Step 1A: Extract and confirm explicitly mentioned dates.
    extracted_dates = extract_confirmed_event_date(
        query=query,
        issue=facts["issue"],
    )
    facts.update(extracted_dates)

    # Step 2: Detect and confirm incident timing.
    # Currently applicable to beneficiary complaints
    # involving treatment denial or additional money.
    if role == "beneficiary" and facts["issue"] in {
        "treatment_denied",
        "extra_money_demand",
    }:

        detected_timing = confirm_detected_timing(query)

        if detected_timing is not None:
            facts["incident_timing"] = detected_timing

    print("\nLet's collect the remaining relevant information.")

    # Step 3: Collect missing facts.
    if role == "beneficiary":
        collect_beneficiary_facts(facts)

    else:
        collect_provider_facts(facts)

    # Step 4: Construct ClaimQuery.
    event_dates = build_event_dates(
        facts=facts,
        role=role,
    )

    claim_query = ClaimQuery(
        query=query,
        user_role=role,
        facts=facts,
        event_dates=event_dates,
    )

    print("\n" + "=" * 60)
    print("             FACT COLLECTION COMPLETE")
    print("=" * 60)

    print("\nPlease review the collected information:\n")

    print(claim_query.model_dump_json(indent=2))

    return claim_query


def main() -> None:
    run_intake()


if __name__ == "__main__":
    main()