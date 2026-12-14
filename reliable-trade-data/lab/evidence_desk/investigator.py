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
            if not any(reason.startswith(source + ':') for reason in reasons):
                reasons.append(f'{source}: no validated mapped record in the supplied snapshot; completeness is not established.')
        else:
            record = record.copy()
            resolved[source] = record
            item = {'source': source, 'as_of': times[source], 'record': record}
            item['id'] = 'E-' + digest(item)[:16]
            evidence.append(item)
    if times['BOOK'] != times['REPORT']:
        reasons.append('Snapshot cutoffs differ; this input does not establish an aligned comparison or its root cause.')
    if reasons:
        packet['decision'] = 'ABSTAIN'
        packet['flags'] = ['INSUFFICIENT_COMPARABLE_EVIDENCE']
        packet['allowed_review_steps'] = ['Obtain aligned, validated snapshots and inspect any quarantined records.']
        packet['baseline_narrative'] = 'Insufficient comparable evidence. No trade correction or regulatory conclusion is supported.'
    else:
        for field in FIELDS:
            a, b = resolved['BOOK'][field], resolved['REPORT'][field]
            if a != b:
                packet['flags'].append(FLAGS[field])
                facts.append({'id': 'F-' + field, 'field': field, 'book_value': a, 'report_value': b,
                              'evidence_ids': [item['id'] for item in evidence]})
        packet['decision'] = 'BREAK' if facts else 'MATCH'
        if facts:
            packet['allowed_review_steps'] = ['Inspect source records and processing history; have a person confirm any proposed remediation.']
            packet['baseline_narrative'] = 'Aligned snapshots disagree on: ' + ', '.join(f['field'] for f in facts) + '. The packet does not establish which source is correct or why they diverged.'
        else:
            packet['allowed_review_steps'] = ['No field discrepancy found within this fixture scope; retain the comparison evidence.']
            packet['baseline_narrative'] = 'The validated mapped states agree on version, status, currency and notional_minor. This is not a valuation or compliance conclusion.'
    if any(f['field'] == 'currency' for f in facts):
        reasons.append('Currencies differ; no cross-currency subtraction, conversion or exposure calculation is performed.')
    packet['packet_id'] = 'P-' + digest(packet)
    return packet

def baseline_answer(packet):
    """Template output for comparison with a future real model, not a model result."""
    return {'packet_id': packet['packet_id'], 'decision': packet['decision'],
            'summary': packet['baseline_narrative'],
            'fact_ids': [f['id'] for f in packet['facts']],
            'evidence_ids': [e['id'] for e in packet['evidence']],
            'review_steps': packet['allowed_review_steps'][:],
            'generation_method': 'deterministic_template'}

def validate_answer_envelope(packet, answer):
    """Mechanical checks only: cannot prove that free-form prose is truthful.

    A semantic human review is still required for unsupported causality, omissions,
    contradictions and the quality of the proposed explanation.
    """
    problems = []
    if answer.get('packet_id') != packet['packet_id']: problems.append('WRONG_PACKET')
    if answer.get('decision') != packet['decision']: problems.append('WRONG_DECISION')
    for field, allowed in [('fact_ids', {f['id'] for f in packet['facts']}),
                           ('evidence_ids', {e['id'] for e in packet['evidence']})]:
        values = answer.get(field)
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            problems.append('INVALID_' + field.upper())
        elif len(values) != len(set(values)) or set(values) != allowed:
            problems.append('INCOMPLETE_OR_UNKNOWN_' + field.upper())
    steps = answer.get('review_steps')
    if not isinstance(steps, list) or not all(isinstance(s, str) for s in steps) or set(steps) != set(packet['allowed_review_steps']):
        problems.append('UNAPPROVED_REVIEW_STEP')
    if not isinstance(answer.get('summary'), str) or not answer['summary'].strip():
        problems.append('MISSING_SUMMARY')
    return problems

def sample_cases():
    def event(source, local_id, version=1, seq=1, status='ACTIVE', amount=10000, currency='USD'):
        return dict(source=source, trade_id=local_id, version=version, arrival_seq=seq,
                    status=status, notional_minor=amount, currency=currency)
    def case(id, events, btime='2026-10-20T16:00:00Z'):
        return dict(id=id, economic_trade_id='SYNTHETIC-NDF-001',
                    sides={'BOOK': {'trade_id':'B-01','as_of':'2026-10-20T16:00:00Z'},
                           'REPORT':{'trade_id':'R-77','as_of':btime}}, events=events)
    a, b = event('BOOK','B-01'), event('REPORT','R-77')
    return [
      case('matched', [a,b]),
      case('cancelled-versus-active', [a,event('BOOK','B-01',2,2,'CANCELLED'),b]),
      case('amendment-version-gap', [a,event('BOOK','B-01',2,2,amount=12000),b]),
      case('misaligned-snapshots', [a,b], '2026-10-20T15:00:00Z'),
      case('conflicting-book-payload', [a,event('BOOK','B-01',amount=13000,seq=2),b]),
      case('missing-report-evidence', [a]),
      case('currency-mismatch', [a,event('REPORT','R-77',currency='EUR')]),
      case('exact-replay', [a,b,copy.deepcopy(a)]),
    ]

if __name__ == '__main__':
    packets = [investigate(case) for case in sample_cases()]
    print(json.dumps({'status':'deterministic prototype; no model invoked',
                      'packets':packets, 'template_answers':[baseline_answer(p) for p in packets]}, indent=2))
