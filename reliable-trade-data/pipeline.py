"""Durable synthetic trade ingestion and evidence preparation. No model or network.

Python 3.8+, SQLite 3.25+. Educational portfolio implementation, AI assisted.
The legacy snapshot engine is preserved in lab/ and remains the semantic oracle.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'lab'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'lab' / 'evidence_desk'))
from trade_state import validate
from investigator import investigate, baseline_answer

SCHEMA_VERSION = '1'
EVENT_FIELDS = ('source', 'trade_id', 'version', 'arrival_seq', 'status', 'notional_minor', 'currency')
BUSINESS_FIELDS = ('source', 'trade_id', 'version', 'status', 'notional_minor', 'currency')
SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta(singleton INTEGER PRIMARY KEY CHECK(singleton=1), version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS batches(
 batch_id TEXT PRIMARY KEY, content_sha256 TEXT NOT NULL,
 input_records INTEGER NOT NULL CHECK(input_records >= 0), committed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS business_events(
 source TEXT NOT NULL, trade_id TEXT NOT NULL, version INTEGER NOT NULL,
 payload_sha256 TEXT NOT NULL, status TEXT NOT NULL, notional_minor INTEGER NOT NULL,
 currency TEXT NOT NULL,
 PRIMARY KEY(source, trade_id, version, payload_sha256));
CREATE TABLE IF NOT EXISTS deliveries(
 batch_id TEXT NOT NULL REFERENCES batches(batch_id), ordinal INTEGER NOT NULL,
 source TEXT NOT NULL, trade_id TEXT NOT NULL, version INTEGER NOT NULL,
 payload_sha256 TEXT NOT NULL, arrival_seq INTEGER NOT NULL, raw_json TEXT NOT NULL,
 PRIMARY KEY(batch_id, ordinal),
 FOREIGN KEY(source, trade_id, version, payload_sha256)
 REFERENCES business_events(source, trade_id, version, payload_sha256));
CREATE VIEW IF NOT EXISTS conflicting_versions AS
 SELECT source, trade_id, version, COUNT(*) AS payload_variants
 FROM business_events GROUP BY source, trade_id, version HAVING COUNT(*) > 1;
CREATE VIEW IF NOT EXISTS quarantined_trades AS
 SELECT DISTINCT source, trade_id FROM conflicting_versions;
CREATE VIEW IF NOT EXISTS current_state AS
 WITH ranked AS (
  SELECT source, trade_id, version, status, notional_minor, currency,
   ROW_NUMBER() OVER(PARTITION BY source, trade_id ORDER BY version DESC) AS position
  FROM business_events b WHERE NOT EXISTS(
   SELECT 1 FROM quarantined_trades q WHERE q.source=b.source AND q.trade_id=b.trade_id))
 SELECT source, trade_id, version, status, notional_minor, currency
 FROM ranked WHERE position=1;
"""


class BatchConflict(ValueError):
    """An immutable batch identifier was reused for different deliveries."""


class InjectedFailure(RuntimeError):
    """Test-only failure before the transaction commits."""


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def sha256(value):
    return hashlib.sha256(canonical_json(value).encode('utf-8')).hexdigest()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), timeout=15, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute('PRAGMA foreign_keys=ON')
        self.connection.execute('PRAGMA synchronous=FULL')
        self.connection.executescript(SCHEMA)
        self.connection.execute('INSERT OR IGNORE INTO schema_meta VALUES (1,?)', (SCHEMA_VERSION,))
        versions = [row[0] for row in self.connection.execute('SELECT version FROM schema_meta')]
        if versions != [SCHEMA_VERSION]:
            self.close()
            raise ValueError('Unsupported schema version; no migration was performed')

    def close(self):
        self.connection.close()

    def ingest(self, batch_id, events, failure_point=None, crash_before_commit=False):
        if not isinstance(batch_id, str) or not batch_id.strip():
            raise ValueError('batch_id must be a nonempty string')
        if not isinstance(events, list):
            raise ValueError('events must be a JSON list')
        if failure_point not in (None, 'after_first_delivery', 'before_commit'):
            raise ValueError('Unknown failure point')
        normalized = []
        for event in events:
            if not isinstance(event, dict) or set(event) != set(EVENT_FIELDS):
                raise ValueError('Event fields must match the documented synthetic contract exactly')
            validate(event)
            normalized.append({field: event[field] for field in EVENT_FIELDS})
        # Ordering is delivery metadata. Multiplicity and arrival_seq remain part of identity.
        content_hash = sha256(sorted(canonical_json(event) for event in normalized))
        conn = self.connection
        conn.execute('BEGIN IMMEDIATE')
        try:
            existing = conn.execute('SELECT content_sha256 FROM batches WHERE batch_id=?', (batch_id,)).fetchone()
            if existing:
                if existing[0] != content_hash:
                    raise BatchConflict('batch_id already committed with different content')
                conn.execute('COMMIT')
                return {'batch_id': batch_id, 'status': 'REPLAYED', 'input_records': len(events),
                        'content_sha256': content_hash}
            conn.execute('INSERT INTO batches VALUES (?,?,?,?)',
                         (batch_id, content_hash, len(events), datetime.now(timezone.utc).isoformat()))
            for ordinal, event in enumerate(normalized):
                business = {field: event[field] for field in BUSINESS_FIELDS}
                payload_hash = sha256(business)
                conn.execute('INSERT OR IGNORE INTO business_events VALUES (?,?,?,?,?,?,?)',
                             (event['source'], event['trade_id'], event['version'], payload_hash,
                              event['status'], event['notional_minor'], event['currency']))
                conn.execute('INSERT INTO deliveries VALUES (?,?,?,?,?,?,?,?)',
                             (batch_id, ordinal, event['source'], event['trade_id'], event['version'],
                              payload_hash, event['arrival_seq'], canonical_json(event)))
                if ordinal == 0 and failure_point == 'after_first_delivery':
                    raise InjectedFailure('Injected failure after first delivery')
            if failure_point == 'before_commit':
                raise InjectedFailure('Injected failure before commit')
            if crash_before_commit:
                # Deliberately bypass Python cleanup, exercised only in a subprocess test.
                os._exit(91)
            conn.execute('COMMIT')
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return {'batch_id': batch_id, 'status': 'COMMITTED', 'input_records': len(events),
                'content_sha256': content_hash}

    def current(self):
        return [dict(row) for row in self.connection.execute(
            'SELECT * FROM current_state ORDER BY source, trade_id')]

    def quarantine(self):
        return [dict(row) for row in self.connection.execute(
            'SELECT * FROM conflicting_versions ORDER BY source, trade_id, version')]

    def counts(self):
        return {name: self.connection.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0]
                for name in ('batches', 'deliveries', 'business_events', 'current_state', 'quarantined_trades')}

    def lineage(self, source, trade_id):
        return [dict(row) for row in self.connection.execute(
            'SELECT batch_id, ordinal, version, arrival_seq, payload_sha256 FROM deliveries '
            'WHERE source=? AND trade_id=? ORDER BY batch_id, ordinal', (source, trade_id))]

    def packet(self, economic_trade_id, book_id, report_id, as_of):
        """Read committed state at invocation; as_of is a caller-declared snapshot label.

        It is NOT an historical/as-of database query or proof of source completeness.
        A SQLite read transaction keeps event input and storage identity aligned.
        """
        conn = self.connection
        conn.execute('BEGIN')
        try:
            rows = [dict(row) for row in conn.execute(
                'SELECT source,trade_id,version,status,notional_minor,currency FROM business_events '
                'ORDER BY source,trade_id,version,payload_sha256')]
            events = [dict(row, arrival_seq=1) for row in rows]
            state_hash = sha256(rows)
            counts = self.counts()
            batches = [dict(row) for row in conn.execute(
                'SELECT batch_id,content_sha256 FROM batches ORDER BY batch_id')]
            packet = investigate({'id': 'durable-synthetic-comparison',
                'economic_trade_id': economic_trade_id, 'events': events,
                'sides': {'BOOK': {'trade_id': book_id, 'as_of': as_of},
                          'REPORT': {'trade_id': report_id, 'as_of': as_of}}})
            conn.execute('COMMIT')
        except BaseException:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            raise
        return {'packet': packet, 'template_answer': baseline_answer(packet),
                'storage_evidence': {'business_state_sha256': state_hash, 'counts': counts,
                                     'committed_batches': batches,
                                     'snapshot_label_is_caller_declared': True}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True)
    commands = parser.add_subparsers(dest='command')
    ingest = commands.add_parser('ingest')
    ingest.add_argument('--batch-id', required=True)
    ingest.add_argument('--input', required=True)
    ingest.add_argument('--crash-before-commit', action='store_true', help='TEST ONLY: exit 91 before COMMIT')
    commands.add_parser('inspect')
    packet = commands.add_parser('packet')
    packet.add_argument('--economic-trade-id', required=True)
    packet.add_argument('--book-id', required=True)
    packet.add_argument('--report-id', required=True)
    packet.add_argument('--as-of', required=True)
    args = parser.parse_args()
    if not args.command:
        parser.error('command required')
    store = Store(args.db)
    try:
        if args.command == 'ingest':
            result = store.ingest(args.batch_id, json.loads(Path(args.input).read_text(encoding='utf-8')),
                                  crash_before_commit=args.crash_before_commit)
        elif args.command == 'packet':
            result = store.packet(args.economic_trade_id, args.book_id, args.report_id, args.as_of)
        else:
            result = {'counts': store.counts(), 'current': store.current(), 'conflicts': store.quarantine()}
        print(json.dumps(result, indent=2))
    finally:
        store.close()


if __name__ == '__main__':
    main()
