# Rules v2 workflow integration

## What changed

- Phase 2 and Phase 3 now load `src/database/phase2_rules_v2.sql` and query `deterministic_rules_v2`.
- Both workflows use the same rule matcher, event-anchored deadline calculator, and validation gate.
- `ClaimQuery.user_role` is now `beneficiary` or `provider`; `assistor` has been removed.
- The selected role represents whose rights are being assessed. A beneficiary must not receive provider-only claim-appeal rights.
- Deadline calculation uses `event_dates`, keyed by the rule's `anchor_event`. It never substitutes `days_since_rejection` for a different event.
- Hour deadlines and calendar-day deadlines are calculated from the supplied event timestamp. Unknown event dates produce a stated limit but no invented remaining-time calculation.
- Rules marked `needs_review` are disclosed as unresolved and are not treated as authoritative.
- Phase 1 remains a plain-RAG workflow and retains `days_since_rejection` only as legacy context.

## Running

Run commands from the `intelligent-system` directory so relative paths to SQL and data files resolve:

```bash
source <your-venv>/bin/activate
python -m compileall -q src app tests
pytest -q
streamlit run app/streamlit_app.py
```

The first Phase 2 or Phase 3 initialization creates/updates `deterministic_rules_v2` in the configured PostgreSQL database. It does not delete the legacy `deterministic_rules` table.

## Entering dates

In the Streamlit sidebar, choose whose rights are involved:

- `beneficiary`: patient/beneficiary grievance route.
- `provider`: hospital-side claim processing, claim rejection appeal, or provider grievance route.

Under **Deadline event dates**, enter the actual date and time for the event relevant to the question, such as `discharge`, `grievance_registered`, `dgno_decision`, `claim_rejection_intimated`, or `preauth_request_raised`. Leave it blank if unknown. The system will not guess the clock-start event.

## Important source-audit caveat

Several v2 entries are intentionally marked `needs_review`, including the out-of-pocket grievance timeline conflict and older provider claim-appeal provisions. The validation gate surfaces these rather than silently treating them as settled policy. Resolve these with a supervisor/domain expert before claiming production readiness.

## Verification status

Python syntax compilation completed. Thirty-eight focused tests passed (role separation, event-anchored deadlines, validation gate, contract checks, and v2 rule provenance). The packaging runtime did not have `psycopg`, so the focused tests used a lightweight import stub for that database driver; database connectivity and the full suite must still be verified in the project virtual environment. Install dependencies from `requirement.txt`, then run `pytest -q` and test against your PostgreSQL instance before using the updated project.
