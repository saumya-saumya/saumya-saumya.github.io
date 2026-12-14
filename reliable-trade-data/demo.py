"""Run a synthetic correction, retry, replay, cancellation and quarantine story."""
import argparse
import json
import platform
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from pipeline import Store, InjectedFailure


def event(source, trade_id, version=1, amount=10000, seq=1, status='ACTIVE'):
    return dict(source=source, trade_id=trade_id, version=version, arrival_seq=seq,
                status=status, notional_minor=amount, currency='USD')


def run(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError('Choose an empty output directory; prior evidence is never overwritten')
    store = Store(output / 'synthetic.sqlite')
    stages = []
    started = time.perf_counter()
    def snapshot(name, expected):
        packet = store.packet('SYNTHETIC-DEMO-1', 'B-01', 'R-77', '2026-12-14T12:00:00Z')
        actual = packet['packet']['decision']
        if actual != expected:
            raise AssertionError((name, expected, actual))
        stages.append({'stage': name, 'expected': expected, 'actual': actual,
                       'current_state': store.current(), **packet})
    try:
        store.ingest('01-baseline', [event('BOOK', 'B-01'), event('REPORT', 'R-77')])
        snapshot('aligned baseline', 'MATCH')
        amendment = [event('BOOK', 'B-01', version=2, amount=12000, seq=2)]
        store.ingest('02-amendment', amendment)
        snapshot('BOOK amended; REPORT still old', 'BREAK')
        before = store.counts()
        replay = store.ingest('02-amendment', amendment)
        assert replay['status'] == 'REPLAYED' and store.counts() == before
        catchup = [event('REPORT', 'R-77', version=2, amount=12000, seq=3)]
        try:
            store.ingest('03-report-catchup', catchup, failure_point='after_first_delivery')
        except InjectedFailure:
            pass
        else:
            raise AssertionError('Failure was not injected')
        assert store.counts() == before
        snapshot('failed catchup leaves committed state unchanged', 'BREAK')
        store.close()
        store = Store(output / 'synthetic.sqlite')
        store.ingest('03-report-catchup', catchup)
        snapshot('retry after reopen catches REPORT up', 'MATCH')
        store.ingest('04-late-old-event', [event('BOOK', 'B-01', seq=100)])
        snapshot('late old event cannot overwrite amendment', 'MATCH')
        store.ingest('05-cancel', [event('BOOK', 'B-01', version=3, seq=101, status='CANCELLED', amount=12000)])
        snapshot('cancellation retained for comparison', 'BREAK')
        store.ingest('06-conflict', [event('BOOK', 'B-01', version=2, amount=12500, seq=102)])
        snapshot('conflicting version requires abstention', 'ABSTAIN')
        report = {'generated_at': datetime.now(timezone.utc).isoformat(),
            'origin': 'AI-assisted synthetic portfolio demonstration; not human check-in activity',
            'environment': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                            'platform': platform.platform()},
            'elapsed_seconds': round(time.perf_counter() - started, 6),
            'checks': {'same_batch_replay_changes_no_counts': True,
                       'injected_failure_changes_no_committed_counts': True,
                       'reopen_and_retry_verified': True},
            'stages': stages,
            'lineage': store.lineage('BOOK', 'B-01'),
            'limits': ['Synthetic simplified trade fields only.',
                       'No actual model invoked or semantic AI accuracy measured.',
                       'No valuation, exposure, regulatory submission or enterprise-scale claim.',
                       'Snapshot label is supplied by caller; no historical as-of database query.',
                       'SQLite local process-recovery checks do not prove distributed or power-loss resilience.']}
        (output / 'evidence.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps({'output': str(output / 'evidence.json'), 'stages_verified': len(stages),
                          'checks': report['checks'], 'elapsed_seconds': report['elapsed_seconds']}, indent=2))
    finally:
        store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    run(parser.parse_args().output)
