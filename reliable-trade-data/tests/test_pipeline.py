import copy
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import Store, BatchConflict, InjectedFailure
from trade_state import reconstruct
from investigator import validate_answer_envelope


def event(source='BOOK', trade_id='B-01', version=1, amount=10000, seq=1, status='ACTIVE'):
    return dict(source=source, trade_id=trade_id, version=version, arrival_seq=seq,
                status=status, notional_minor=amount, currency='USD')


class DurablePipelineTests(unittest.TestCase):
    def setUp(self):
        # Retain generated test evidence; never delete user content or test history.
        self.folder = Path(tempfile.mkdtemp(prefix='saumya-durable-test-'))
        self.path = self.folder / 'state.sqlite'
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()

    def test_reopen_preserves_committed_state(self):
        self.store.ingest('base', [event()])
        expected = self.store.current()
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.current(), expected)

    def test_exact_batch_replay_changes_no_counts(self):
        batch = [event(), event('REPORT', 'R-77')]
        self.store.ingest('base', batch)
        before = self.store.counts()
        result = self.store.ingest('base', list(reversed(batch)))
        self.assertEqual(result['status'], 'REPLAYED')
        self.assertEqual(self.store.counts(), before)

    def test_changed_batch_identifier_is_rejected_atomically(self):
        self.store.ingest('same', [event()])
        before = self.store.counts()
        with self.assertRaises(BatchConflict):
            self.store.ingest('same', [event(amount=9000)])
        self.assertEqual(self.store.counts(), before)

    def test_repeated_delivery_across_batches_retains_lineage_not_business_duplicates(self):
        self.store.ingest('first', [event()])
        self.store.ingest('redelivery', [event(seq=99)])
        self.assertEqual(self.store.counts()['business_events'], 1)
        self.assertEqual(len(self.store.lineage('BOOK', 'B-01')), 2)

    def test_correction_replaces_amount_without_adding_delta_twice(self):
        self.store.ingest('base', [event()])
        correction = event(version=2, amount=12000, seq=2)
        self.store.ingest('correction', [correction, copy.deepcopy(correction)])
        self.assertEqual(self.store.current()[0]['notional_minor'], 12000)
        self.assertEqual(self.store.counts()['business_events'], 2)

    def test_late_old_version_cannot_resurrect_cancelled_trade(self):
        self.store.ingest('cancel', [event(version=2, status='CANCELLED', seq=2)])
        self.store.ingest('late', [event(seq=100)])
        self.assertEqual(self.store.current()[0]['status'], 'CANCELLED')

    def test_same_version_conflict_withholds_entire_trade(self):
        self.store.ingest('base', [event()])
        self.store.ingest('conflict', [event(amount=9000, seq=2)])
        self.store.ingest('newer', [event(version=2, amount=12000, seq=3)])
        self.assertEqual(self.store.current(), [])
        self.assertEqual(self.store.quarantine()[0]['payload_variants'], 2)

    def test_invalid_later_row_rolls_back_whole_batch(self):
        invalid = event('REPORT', 'R-77')
        invalid['notional_minor'] = True
        with self.assertRaises(ValueError):
            self.store.ingest('invalid', [event(), invalid])
        self.assertEqual(self.store.counts()['batches'], 0)
        self.assertEqual(self.store.counts()['deliveries'], 0)

    def test_unknown_fields_are_not_silently_discarded(self):
        invalid = dict(event(), employer_secret='never ingest this')
        with self.assertRaises(ValueError):
            self.store.ingest('unknown-field', [invalid])

    def test_injected_mid_batch_failure_leaves_no_partial_commit_and_retry_works(self):
        self.store.ingest('base', [event()])
        before = self.store.counts()
        batch = [event(version=2, amount=12000), event('REPORT', 'R-77')]
        with self.assertRaises(InjectedFailure):
            self.store.ingest('retry', batch, failure_point='after_first_delivery')
        self.assertEqual(self.store.counts(), before)
        self.assertEqual(self.store.ingest('retry', batch)['status'], 'COMMITTED')

    def test_process_exit_before_commit_is_recovered_on_reopen(self):
        self.store.ingest('base', [event()])
        before = self.store.counts()
        path = self.folder / 'crash-batch.json'
        path.write_text(json.dumps([event(version=2, amount=12000)]), encoding='utf-8')
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'pipeline.py'),
            '--db', str(self.path), 'ingest', '--batch-id', 'crashed', '--input', str(path),
            '--crash-before-commit'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 91, result.stderr.decode(errors='replace'))
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.counts(), before)
        self.assertEqual(self.store.ingest('crashed', [event(version=2, amount=12000)])['status'], 'COMMITTED')

    def test_two_connections_reusing_batch_id_do_not_duplicate(self):
        other = Store(self.path)
        try:
            self.store.ingest('same', [event()])
            self.assertEqual(other.ingest('same', [event()])['status'], 'REPLAYED')
        finally:
            other.close()
        self.assertEqual(self.store.counts()['deliveries'], 1)

    def test_randomized_arrival_orders_match_legacy_semantics(self):
        events = [event(), event(version=2, amount=12000), event(version=2, amount=12000, seq=4),
                  event('REPORT', 'R-77'), event('REPORT', 'R-77', version=2, amount=12000),
                  event('BOOK', 'B-CONFLICT'), event('BOOK', 'B-CONFLICT', amount=9999)]
        expected = reconstruct(events)['latest']
        shuffled = copy.deepcopy(events)
        random.Random(91).shuffle(shuffled)
        for i, row in enumerate(shuffled):
            self.store.ingest('part-' + str(i), [row])
        self.assertEqual(self.store.current(), expected)

    def test_committed_packet_has_grounded_facts_and_batch_provenance(self):
        self.store.ingest('base', [event(), event('REPORT', 'R-77')])
        self.store.ingest('amend', [event(version=2, amount=12000)])
        output = self.store.packet('SYNTHETIC-1', 'B-01', 'R-77', '2026-12-14T12:00:00Z')
        self.assertEqual(output['packet']['decision'], 'BREAK')
        self.assertEqual(validate_answer_envelope(output['packet'], output['template_answer']), [])
        self.assertEqual(len(output['storage_evidence']['committed_batches']), 2)

    def test_conflicted_packet_abstains(self):
        self.store.ingest('base', [event(), event('REPORT', 'R-77')])
        self.store.ingest('conflict', [event(amount=9999)])
        output = self.store.packet('SYNTHETIC-1', 'B-01', 'R-77', '2026-12-14T12:00:00Z')
        self.assertEqual(output['packet']['decision'], 'ABSTAIN')

    def test_sqlite_integrity_and_foreign_keys(self):
        self.store.ingest('base', [event()])
        self.assertEqual(self.store.connection.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertEqual(self.store.connection.execute('PRAGMA foreign_key_check').fetchall(), [])


if __name__ == '__main__':
    unittest.main()
