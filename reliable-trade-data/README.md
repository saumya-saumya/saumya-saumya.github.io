# Reliable derivatives data for AI

A small, runnable portfolio project: reconstruct synthetic trade state, ingest
deliveries atomically, handle corrections and replay, and prepare evidence for a
read-only AI explanation interface. Python + SQL + SQLite, standard library only.

**Status:** AI-assisted educational implementation. No actual model is invoked.
The original snapshot implementation is preserved under `lab/`. This release adds
durable storage and executable recovery checks; it is not independent interview
evidence or a production regulatory system.

## Run in five minutes

Python 3.8+ with SQLite 3.25+ is sufficient. No account, key or package installation.
From this directory:

```console
python -m unittest discover -s tests -v
python -m unittest discover -s lab -p test_trade_state.py -v
python -m unittest discover -s lab/evidence_desk -p test_investigator.py -v
python demo.py --output runs/my-first-demo
python benchmark.py --output runs/my-first-benchmark --trades 5000
```

Use a new output directory on each run. Previous evidence and databases are never
overwritten by the demo. The generated `evidence.json` includes expected/actual
decisions, state, packet citations, committed batch hashes and limitations.

## Why this problem matters

An amended notional is a replacement value, not an amount to add on every delivery.
An older event arriving later must not resurrect a cancelled trade. Two different
payloads for the same source/trade/version should not be silently resolved by
arrival order. A downstream explanation should abstain when evidence is not
comparable instead of inventing an operational cause or recommending a trade repair.

## Data flow

```text
synthetic deliveries
       |
 strict contract validation
       |
 one SQLite transaction per immutable batch identity
       +-- delivery lineage (every delivery retained)
       +-- business-version variants (same payload deduplicated)
       +-- committed batch ledger (content SHA-256)
       |
 conflict quarantine -> SQL current-state view -> mapped BOOK/REPORT comparison
                                                   |
                             evidence packet + deterministic template baseline
                                                   |
                            external candidate envelope checks / human review
```

### Business rules and keys

- A delivery is `(batch_id, ordinal)`; raw JSON and arrival sequence are lineage.
- Business identity is `(source, trade_id, version)`.
- A repeated business payload does not create another business event. Its delivery
  remains visible even when it comes in a different batch.
- A higher version replaces prior business values. Cancellation remains in current
  state and must not be filtered out before ranking.
- Conflicting payloads at any version conservatively quarantine the entire source
  trade. There is no automated conflict-resolution or unquarantine workflow.
- Source-local IDs are linked only by an explicitly supplied synthetic mapping.
- Batch identity includes the multiset of complete delivery records, including
  arrival sequence. Reordering the same input is replay; changing its multiplicity
  or any value under an already committed batch ID is rejected.

### Atomicity and recovery

Validation precedes mutation. The ledger, business variants and deliveries commit
together under `BEGIN IMMEDIATE`, SQLite foreign keys and `synchronous=FULL`.
Readers consume committed state. Tests inject an exception mid-batch and a real
process exit before commit, reopen the database, verify no partial state, then retry.
These are **local process-recovery checks**, not proof of power-loss safety,
distributed exactly-once processing, backup restoration or a production SLA.

### AI boundary

`packet` produces deterministic facts, citations, permitted review steps and
explicit unknowns. `evaluate_candidate.py` checks packet IDs, decisions, citations
and action envelopes for an externally supplied candidate answer. It never calls
an API. Its checks do **not** establish prose truth, causal validity or model benefit.
The preserved test suite explicitly demonstrates that semantic-review limitation.
No model accuracy, human-review result or inference latency is claimed.

## CLI

```console
python pipeline.py --db runs/example.sqlite ingest --batch-id batch-001 --input events.json
python pipeline.py --db runs/example.sqlite inspect
python pipeline.py --db runs/example.sqlite packet --economic-trade-id SYNTHETIC-1 --book-id B-01 --report-id R-77 --as-of 2026-12-14T12:00:00Z
python evaluate_candidate.py --packet packet.json --answer candidate.json
```

An event has exactly `source`, `trade_id`, `version`, `arrival_seq`, `status`,
`notional_minor`, `currency`. Integers must be actual integers, not booleans.
Versions/sequences are positive, notional is nonnegative, status is ACTIVE or
CANCELLED and this deliberately small example supports USD/EUR only.

`as_of` is a caller-declared snapshot label. The packet reads committed state at
invocation, not historical state as of that timestamp. Source completeness is not
established. Dates in demo fixtures are labels, not real trades.

## Reviewable evidence and limitations

See `verification.json` and `sample-evidence/` for this release's assistant-observed
checks and local measurements. A fresh run is the best way to inspect the work.
No employer data/code, customer records, ISDA text or proprietary confirmations.
No valuation, risk/exposure calculation, CDM conformance, regulatory rules engine,
automated regulatory submission, production integration or enterprise scale claim.
The complete state is reconstructed to prepare a packet, so packet generation is
not designed for large-scale low-latency serving. Local SQLite serializes writers.

Potential next work, not completed: independently reviewed evaluation cases, a real
model comparison, migrations, operator-approved conflict resolution, source
completeness contracts, authentication and measured distributed recovery.

## Ownership and provenance

Prepared for Saumya's portfolio with Codex assistance on December 14, 2026. Original
October 2026 Trade State Lab and Evidence Desk files are retained. Execution
evidence records assistant-run verification, not Saumya's independent walkthrough.

References: [Airflow repeatable tasks](https://airflow.apache.org/docs/apache-airflow/stable/best-practices.html#creating-a-task),
[Snowflake ROW_NUMBER](https://docs.snowflake.com/en/sql-reference/functions/row_number),
[SQLite atomic commit](https://www.sqlite.org/atomiccommit.html),
[dbt unit testing](https://docs.getdbt.com/docs/build/unit-tests).
