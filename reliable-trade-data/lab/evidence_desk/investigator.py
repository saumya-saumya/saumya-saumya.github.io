"""A deterministic reconciliation baseline, not an LLM or compliance engine.

Uses the existing Trade State Lab without changing it. All fixtures are synthetic.
Run: python investigator.py. No network, model or third-party package is used.
"""
from __future__ import annotations
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from trade_state import reconstruct

FIELDS = ('version', 'status', 'currency', 'notional_minor')
FLAGS = {'version': 'VERSION_DISAGREEMENT', 'status': 'STATUS_DISAGREEMENT',
         'currency': 'CURRENCY_DISAGREEMENT', 'notional_minor': 'NOTIONAL_DISAGREEMENT'}

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def utc_instant(value):
    moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError('snapshot timestamps must include an explicit timezone')
    return moment.astimezone(timezone.utc).isoformat()

def investigate(case):
    case = copy.deepcopy(case)
    if not isinstance(case.get('id'), str) or not case['id']:
        raise ValueError('case ID required')
    if set(case['sides']) != {'BOOK', 'REPORT'}:
        raise ValueError('explicit BOOK and REPORT sides required')
    # A reviewed mapping connects source-local IDs. Equal text IDs do not imply a match.
    if not isinstance(case.get('economic_trade_id'), str) or not case['economic_trade_id']:
        raise ValueError('explicit synthetic economic trade identity required')
    state = reconstruct(case['events'])
    evidence, facts = [], []
    resolved, reasons = {}, []
    times = {source: utc_instant(case['sides'][source]['as_of']) for source in ('BOOK', 'REPORT')}
    packet = {'case_id': case['id'], 'economic_trade_id': case['economic_trade_id'],
              'origin': 'synthetic educational fixture', 'decision': None,
              'flags': [], 'evidence': evidence, 'facts': facts, 'unknowns': reasons,
              'allowed_review_steps': [], 'baseline_narrative': ''}
    for source in ('BOOK', 'REPORT'):
        trade_id = case['sides'][source]['trade_id']
        if {'source': source, 'trade_id': trade_id} in state['quarantined']:
            reasons.append(f'{source}: conflicting business-version payloads; current state withheld.')
        record = next((row for row in state['latest'] if row['source'] == source and row['trade_id'] == trade_id), None)
        if record is None:
            if not any(reason.startswith(source +…1579 tokens truncated…terministic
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
