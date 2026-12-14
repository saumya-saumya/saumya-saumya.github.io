DERIVATIVES EVIDENCE DESK — local starter, 20 October 2026

Goal: explain observable derivatives reconciliation discrepancies with linked
evidence, while keeping trade reconstruction and comparisons deterministic.
This extends Trade State Lab in the parent folder; the original files are retained.

Run from this directory with the same Python environment as Trade State Lab:
  python investigator.py
  python -m unittest -v test_investigator.py

Current implementation: eight synthetic paired-snapshot examples, deterministic
classification, record citations and packet hashes, a non-LLM template baseline,
and mechanical answer-envelope checks. No API key, model, network or package is used.
It is NOT an AI system already evaluated, a regulatory rules engine, a CDM-conformant
implementation, a valuation engine or a production reconciliation platform.

Source-local IDs are joined only through an explicit reviewed synthetic mapping.
Snapshots must have equal timezone-aware instants before comparison. Conflicts or
missing evidence force abstention. Latest state uses the parent's version/quarantine
policy. Currencies are not converted; no economic loss or exposure is calculated.
The simplified fields do not represent all NDF economics, trade matching or EMIR/ASIC.

The AI layer is a planned read-only explanation draft, after reliable ingestion,
correction, recovery and provenance gates. The mechanical validator can reject wrong
packet IDs, decisions, missing/unknown citations and unapproved actions. It cannot
establish that prose is true. A test deliberately demonstrates that limitation.

Next: Saumya independently reviews expected outputs and explains one unfamiliar
case; then build durable ingestion/recovery evidence. Expand to 40 domain-reviewed
cases across root-cause families and split related variants together to avoid
train/test leakage. Lock held-out cases before prompt tuning. Compare a real model
against the template on citation correctness, unsupported causes, contradiction,
abstention, human time, latency and cost. Model benefit must be measured, not assumed.

Eight synthetic scenarios do not establish market performance. This starter was
prepared with AI assistance; passing tests does not demonstrate Saumya's independent
competence. No employer code/data, private confirmations or correspondence is used.
See project-brief.html for research, scope, visibility plan and evidence gates.
