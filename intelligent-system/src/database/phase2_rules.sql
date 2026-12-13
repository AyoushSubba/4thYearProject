CREATE TABLE IF NOT EXISTS deterministic_rules (
    rule_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    rejection_code TEXT,
    authority TEXT NOT NULL,
    max_deadline_days INTEGER NOT NULL,
    day_type TEXT NOT NULL CHECK (day_type IN ('calendar', 'working')),
    allowed_recourse TEXT NOT NULL,
    protection_note TEXT NOT NULL,
    source_title TEXT NOT NULL,
    clause_ref TEXT NOT NULL,
    effective_date TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO deterministic_rules (
    rule_id, category, rejection_code, authority, max_deadline_days, day_type,
    allowed_recourse, protection_note, source_title, clause_ref, effective_date
) VALUES
(
    'RULE-GRV-DGNO-15D',
    'grievance_redressal',
    NULL,
    'District Grievance Nodal Officer (DGNO) / CGRMS (Helpline 14555)',
    15,
    'calendar',
    'Register grievance on CGRMS or via DGNO/PMAM; DGNO resolves within 15 days under the Direct or GRC channel.',
    'Cashless access to timely and quality care must remain uncompromised while a grievance is processed.',
    'AB-PMJAY Grievance Redressal Guidelines (NHA)',
    'Grievance Redressal Matrix / DGNO TAT',
    'current'
),
(
    'RULE-GRV-APPEAL-30D',
    'grievance_appeal',
    NULL,
    'State Grievance Nodal Officer (SGNO) / Grievance Redressal Committee (GRC)',
    30,
    'calendar',
    'Reopen a resolved grievance or file an appeal against a DGNO/GRC decision within 30 days of resolution.',
    'Aggrieved beneficiaries and hospitals have the right to escalate unresolved or unsatisfactory decisions.',
    'AB-PMJAY Grievance Redressal Guidelines (NHA)',
    'Appeal / Reopen Window',
    'current'
),
(
    'RULE-CLAIM-DOC-7D',
    'missing_documents',
    'REJ DOC',
    'State Health Agency (SHA) / Insurer via Hospital MEDCO',
    7,
    'calendar',
    'Hospital must submit physical/supporting claim documents to the SHA/Insurer within 7 days of patient discharge.',
    'Beneficiaries must not be asked to pay cash for covered package services due to hospital documentation delays.',
    'AB-PMJAY Document & Claims SOP (NHA)',
    'Post-Discharge Document Submission',
    'current'
),
(
    'RULE-OOP-CASH-15D',
    'out_of_pocket_demand',
    NULL,
    'District Grievance Nodal Officer (DGNO) / CGRMS (14555 / 1800111565)',
    15,
    'calendar',
    'Lodge an immediate out-of-pocket / cash-demand complaint on CGRMS with receipts or demand proof for DGNO audit.',
    'Hospitals are strictly prohibited from demanding cash for covered AB-PMJAY packages; all payments are electronic to the hospital.',
    'AB-PMJAY Grievance Redressal Guidelines (NHA)',
    'Beneficiary Cashless Protection',
    'current'
)
ON CONFLICT (rule_id) DO UPDATE SET
    authority = EXCLUDED.authority,
    max_deadline_days = EXCLUDED.max_deadline_days,
    day_type = EXCLUDED.day_type,
    allowed_recourse = EXCLUDED.allowed_recourse,
    protection_note = EXCLUDED.protection_note,
    source_title = EXCLUDED.source_title,
    clause_ref = EXCLUDED.clause_ref,
    is_active = TRUE;
    