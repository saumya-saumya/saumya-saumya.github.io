"""Measure one local synthetic run; this is not an enterprise-scale benchmark."""
import argparse
import json
import platform
import sqlite3
import time
from pathlib import Path

from pipeline import Store


def run(output, trade_count):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError('Use an empty output directory to preserve previous evidence')
    rows = [dict(source='BOOK', trade_id='SYNTH-%06d' % i, version=v, arrival_seq=v,
                 status='ACTIVE', notional_minor=10000 + v, currency='USD')
            for i in range(trade_count) for v in (1, 2)]
    store = Store(output / 'benchmark.sqlite')
    try:
        start = time.perf_counter()
        store.ingest('synthetic-benchmark', rows)
        ingest = time.perf_counter() - start
        start = time.perf_counter()
        result = store.ingest('synthetic-benchmark', rows)
        replay = time.perf_counter() - start
        start = time.perf_counter()
        current = store.current()
        read = time.perf_counter() - start
        assert result['status'] == 'REPLAYED' and len(current) == trade_count
        assert all(row['version'] == 2 and row['notional_minor'] == 10002 for row in current)
        report = {'origin': 'single assistant-run local synthetic measurement',
            'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
            'platform': platform.platform(), 'input_records': len(rows), 'trades': trade_count,
            'ingest_seconds': round(ingest, 6), 'same_batch_replay_seconds': round(replay, 6),
            'current_state_read_seconds': round(read, 6), 'counts': store.counts(),
            'limits': 'One local SQLite run, no distributed throughput or production SLA established.'}
        (output / 'benchmark.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
    finally:
        store.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--trades', type=int, default=5000)
    args = parser.parse_args()
    if args.trades < 1 or args.trades > 100000:
        parser.error('--trades must be between 1 and 100000')
    run(args.output, args.trades)
