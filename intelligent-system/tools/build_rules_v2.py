"""Build src/database/phase2_rules_v2.sql from the crawled corpus.

Every rule must be located in a real chunk of data/processed/chunks.jsonl:
the script finds the chunk containing `check` (a short phrase from the source
that carries the number) and records its id/page/url. If the phrase is not
found the build FAILS - no rule is written without evidence.

    python3 tools/build_rules_v2.py [chunks.jsonl]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CHUNKS = Path(sys.argv[1] if len(sys.argv) > 1 else "data/processed/chunks.jsonl")
OUT = Path("src/database/phase2_rules_v2.sql")

NHA_GRV = "AB-PMJAY Grievance Redressal Guidelines (NHA)"
NHA_GRV_URL = "https://hem.nha.gov.in/GrievanceRedressal.pdf"
CLAIM_SETTLE = "Guidelines on Claim Settlement"
HOSP_TXN = "Guidelines on Process for Hospital Transaction"
POOR_CONN = "Guidelines for usage of Software in Poor Connectivity Scenarios"


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\u2019", "'")).lower()


rows = [json.loads(l) for l in CHUNKS.open(encoding="utf-8")]
for r in rows:
    r["_n"] = norm(r["content"])


def locate(title: str, check: str, also: str | None = None) -> dict:
    for r in rows:
        if title in r["source_title"] and check in r["_n"] and (also is None or also in r["_n"]):
            return r
    raise SystemExit(f"NOT FOUND in corpus: [{title}] {check!r}")


# (rule_id, category, role, trigger, authority, value, unit, anchor, recourse, escalates_to,
#  protection, title, url_override, check, also, status, notes)
R = [
 ("RULE-GRV-BEN-PROV-48H", "grievance_redressal", "beneficiary",
  "Beneficiary grievance against an empanelled provider registered BEFORE discharge: treatment denied at admission, extra money demanded for a covered package, or PM-JAY card not returned at discharge.",
  "District Grievance Nodal Officer (DGNO)", 48, "hours", "grievance_registered",
  "Register the grievance with the DGNO. If the DGNO does not resolve it within 48 hours, the case is referred to the DGRC.",
  None, None, NHA_GRV, NHA_GRV_URL, "if not resolved in 48 hours by dgno", None, "verified_in_corpus",
  "Table 1 (section 7.1), row 1."),
 ("RULE-GRV-BEN-PROV-15D", "grievance_redressal", "beneficiary",
  "Beneficiary grievance against an empanelled provider registered AT or AFTER discharge: treatment denied, or extra money demanded for a covered package.",
  "District Grievance Nodal Officer (DGNO)", 15, "calendar_days", "grievance_registered",
  "Register the grievance with the DGNO, who has 15 days. If either party is unsatisfied, appeal to the DGRC within 30 days of the DGNO decision.",
  "RULE-GRV-ESC-DGRC-30D", None, NHA_GRV, NHA_GRV_URL, "dgno 15 days dgrc (within 30 days of the dgno decision)", None, "verified_in_corpus",
  "Table 1 row 2. Section 7.2 separately says out-of-pocket demands are resolved within 48 hours; see RULE-GRV-OOP-ANY-48H."),
 ("RULE-GRV-OOP-ANY-48H", "out_of_pocket_demand", "beneficiary",
  "Beneficiary grievance about eligibility, hospitalisation, denial of services or a demand for any out-of-pocket payment by the empanelled provider or its agents.",
  "District Grievance Nodal Officer (DGNO)", 48, "hours", "grievance_registered",
  "Complain to the DGNO; section 7.2 says such grievances shall be resolved within 48 hours of receipt of the complaint/appeal.",
  None, None, NHA_GRV, NHA_GRV_URL, "shall be resolved within 48 hours of receipt of the complaint", None, "needs_review",
  "CONFLICT INSIDE THE SOURCE: Table 1 gives 15 days when the grievance is registered after discharge, section 7.2 gives 48 hours without that distinction. Decide with your teacher which governs, or present both."),
 ("RULE-GRV-ESC-DGRC-30D", "grievance_appeal", "both",
  "Either party is unsatisfied with the DGNO decision.",
  "District Grievance Redressal Committee (DGRC)", 30, "calendar_days", "dgno_decision",
  "Appeal to the DGRC within 30 days of the DGNO order. The DGRC has 30 days to resolve the grievance.",
  "RULE-GRV-ESC-SGRC-30D", None, NHA_GRV, NHA_GRV_URL, "they can appeal to dgrc within 30 days of the dgno order", None, "verified_in_corpus",
  "Replaces the old RULE-GRV-APPEAL-30D, which named 'SGNO / GRC' as the first appeal level. Per Table 1 the first appeal goes to the DGRC."),
 ("RULE-GRV-ESC-SGRC-30D", "grievance_appeal", "both",
  "Either party is unsatisfied with the DGRC decision.",
  "State Grievance Redressal Committee (SGRC)", 30, "calendar_days", "dgrc_decision",
  "Appeal to the SGRC within 30 days of the DGRC decision. The SGRC has 30 days to resolve it. For beneficiary-vs-provider grievances the SGRC decision is final.",
  "RULE-GRV-ESC-NGRC-30D", None, NHA_GRV, NHA_GRV_URL, "they can appeal to sgrc within 30 days", None, "verified_in_corpus",
  "NGRC is the next level only for provider-vs-insurer claim grievances (Table 1, last rows)."),
 ("RULE-GRV-ESC-NGRC-30D", "grievance_appeal", "provider",
  "Provider-vs-insurer/ISA/TPA/SHA claim grievance: either party is unsatisfied with the SGRC order.",
  "National Grievance Redressal Committee (NGRC)", 30, "calendar_days", "sgrc_decision",
  "Approach the NGRC within 30 days of the SGRC order. The NGRC decision is final and binding.",
  None, None, NHA_GRV, NHA_GRV_URL, "they may approach the ngrc within 30 days of the sgrc order", None, "verified_in_corpus", None),
 ("RULE-CLM-PROV-GRV-15D", "claim_rejection_grievance", "provider",
  "Empanelled provider grievance that a claim was rejected by the insurer or the full claim amount was not paid.",
  "DGNO / DGRC", 15, "calendar_days", "grievance_registered",
  "File the grievance; the DGNO has 15 days from receipt. If not resolved in 15 days it is referred to the DGRC; either party may appeal to the DGRC within 30 days of the DGNO order.",
  "RULE-GRV-ESC-DGRC-30D", None, NHA_GRV, NHA_GRV_URL, "15 days of receipt of grievance", "claims rejected by insurer or full claim amount not paid", "verified_in_corpus",
  "Table 1, provider rows."),
 ("RULE-CLM-PROV-APPEAL-DGC-30D", "claim_rejection_appeal", "provider",
  "Trust/Insurer rejected a claim and the empanelled provider believes the claim is payable.",
  "District-level Grievance Committee (DGC)", 30, "calendar_days", "claim_rejection_intimated",
  "The provider may appeal to the DGC within 30 days of the rejection being intimated to the hospital. The DGC or insurer may reopen the claim if proper claim documents are submitted.",
  "RULE-CLM-PROV-APPEAL-SGC-30D", None, CLAIM_SETTLE, None, "within thirty (30) days of the said rejection being intimated", None, "needs_review",
  "Right of appeal belongs to the PROVIDER, not the beneficiary. This guideline uses old PMRSSM naming (DGC/SGC) and has no effective date in the corpus; confirm whether the 2022 Grievance Redressal Guidelines (DGRC/SGRC/NGRC) supersede it."),
 ("RULE-CLM-PROV-APPEAL-SGC-30D", "claim_rejection_appeal", "provider",
  "Trust/Insurer or provider is unsatisfied with the DGC decision on a claim appeal.",
  "State-level Grievance Committee (SGC)", 30, "calendar_days", "dgc_decision",
  "Refer an appeal to the SGC within 30 days of the DGC decision, failing which the DGC decision is final. The SGC decision is final and binding.",
  None, None, CLAIM_SETTLE, None, "on the decision of the dgc within thirty days", None, "needs_review",
  "Same vintage caveat as RULE-CLM-PROV-APPEAL-DGC-30D."),
 ("RULE-CLM-PAY-AFTER-DIRECTION-15D", "claim_payment", "provider",
  "DGC (if no appeal) or SGC directs the Trust/Insurer to pay a claim amount.",
  "Trust / Insurer", 15, "calendar_days", "dgc_or_sgc_direction",
  "The Trust/Insurer must pay within 15 days of the direction; delay attracts interest of 1% per week or part thereof.",
  None, None, CLAIM_SETTLE, None, "shall pay the amount within 15 days", None, "needs_review",
  "Same vintage caveat as the DGC/SGC rules."),
 ("RULE-CLM-TAT-15D", "claim_processing", "both",
  "Claim raised by the empanelled provider and awaiting a decision from the Trust/Insurer.",
  "Trust / Insurer", 15, "calendar_days", "claim_documents_accessible",
  "The Trust/Insurer must accept/reject or pay/investigate within 15 calendar days (30 calendar days for claims outside the State). The clock starts when all claim documents are accessible to the Trust/Insurer.",
  None, None, CLAIM_SETTLE, None, "no longer than 15 calendar days", None, "needs_review",
  "Vintage caveat applies (PMRSSM-era guideline)."),
 ("RULE-CLM-DOCS-24H", "claim_documents", "provider",
  "Empanelled provider uploading claim documents after a beneficiary is discharged (normal online process).",
  "Empanelled Healthcare Provider (EHCP)", 24, "hours", "discharge",
  "The EHCP is expected to upload all claim-related documents within 24 hours of discharge.",
  None, None, CLAIM_SETTLE, None, "within 24 hours of discharge of the beneficiary", None, "needs_review",
  "Replaces RULE-CLAIM-DOC-7D for online claims. The 7-day figure only exists for offline claims (RULE-CLM-OFFLINE-DOCS-7D). Public EHCP timelines may be relaxed by the SHA per the model agreements."),
 ("RULE-CLM-OFFLINE-DOCS-7D", "claim_documents", "provider",
  "Claim raised through the offline / poor-connectivity arrangement.",
  "State Health Agency (SHA) / Insurer-ISA", 7, "calendar_days", "discharge",
  "For offline claims the physical documents must be sent to the SHA within 7 days of discharge of the patient.",
  None, None, POOR_CONN, None, "within 7 days of discharge of the patient", None, "verified_in_corpus",
  "This is the source of the old 7-day rule. It applies only to offline claims, and it was previously cited to the Document & Claims SOP, which contains no such clause."),
 ("RULE-PREAUTH-6H-DEEMED", "pre_authorisation", "provider",
  "Pre-authorisation request raised by the hospital and awaiting the insurer/trust decision.",
  "Insurance company / Trust", 6, "hours", "preauth_request_raised",
  "The insurer/trust must approve or reject within 6 hours; if it fails to do so the request is deemed approved after 6 hours by default.",
  None, None, HOSP_TXN, None, "deemed to be approved after 6 hours", None, "needs_review",
  "Source is a transaction-process guideline with no effective date; confirm it is current."),
]

cols = ("rule_id, category, applies_to_role, trigger_condition, authority, deadline_value, deadline_unit, "
        "anchor_event, allowed_recourse, escalates_to_rule_id, protection_note, source_title, source_url, "
        "source_page, source_chunk_id, source_check, verification_status, notes")


def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


values, prov = [], []
for (rid, cat, role, trig, auth, val, unit, anchor, rec, esc, prot, title, url, check, also, status, notes) in R:
    ch = locate(title, check, also)
    url = url or ch["url"]
    values.append("(" + ", ".join(q(x) for x in (rid, cat, role, trig, auth, val, unit, anchor, rec, esc, prot,
                                                  title, url, int(ch["page_number"]), ch["chunk_id"], check, status, notes)) + ")")
    prov.append({"rule_id": rid, "chunk_id": ch["chunk_id"], "page": int(ch["page_number"]), "source": title, "check": check})

upd = ", ".join(f"{c.strip()} = EXCLUDED.{c.strip()}" for c in cols.split(",") if c.strip() != "rule_id")
sql = f"""-- GENERATED by tools/build_rules_v2.py from data/processed/chunks.jsonl. Do not hand-edit values;
-- change the script and rebuild so every rule keeps a verified source chunk.
CREATE TABLE IF NOT EXISTS deterministic_rules_v2 (
    rule_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    applies_to_role TEXT NOT NULL CHECK (applies_to_role IN ('beneficiary', 'provider', 'both')),
    trigger_condition TEXT NOT NULL,
    authority TEXT NOT NULL,
    deadline_value INTEGER,
    deadline_unit TEXT CHECK (deadline_unit IN ('hours', 'calendar_days', 'working_days')),
    anchor_event TEXT NOT NULL,
    allowed_recourse TEXT NOT NULL,
    escalates_to_rule_id TEXT,
    protection_note TEXT,
    source_title TEXT NOT NULL,
    source_url TEXT,
    source_page INTEGER NOT NULL,
    source_chunk_id TEXT NOT NULL,
    source_check TEXT NOT NULL,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('verified_in_corpus', 'needs_review')),
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO deterministic_rules_v2 ({cols}) VALUES
{(","+chr(10)).join(values)}
ON CONFLICT (rule_id) DO UPDATE SET {upd}, is_active = TRUE;
"""
OUT.write_text(sql, encoding="utf-8")
Path("data/eval/rules_v2_provenance.json").write_text(json.dumps(prov, indent=1), encoding="utf-8")
print(f"wrote {OUT} with {len(R)} rules; all {len(R)} located in corpus")
for p in prov:
    print(f'  {p["rule_id"]:34s} p{p["page"]:<3} {p["chunk_id"]}')
