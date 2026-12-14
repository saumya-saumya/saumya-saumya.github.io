import copy
import unittest
from investigator import investigate, sample_cases, baseline_answer, validate_answer_envelope

class InvestigatorTests(unittest.TestCase):
    def case(self, name): return copy.deepcopy(next(c for c in sample_cases() if c['id']==name))
    def test_matched_states_have_no_break(self):
        p=investigate(self.case('matched'));self.assertEqual(p['decision'],'MATCH');self.assertEqual(p['facts'],[])
    def test_status_disagreement_retains_cancellation(self):
        p=investigate(self.case('cancelled-versus-active'));self.assertEqual(p['decision'],'BREAK')
        fact=next(f for f in p['facts'] if f['field']=='status');self.assertEqual((fact['book_value'],fact['report_value']),('CANCELLED','ACTIVE'))
    def test_snapshot_misalignment_abstains(self):
        self.assertEqual(investigate(self.case('misaligned-snapshots'))['decision'],'ABSTAIN')
    def test_timezone_equivalent_snapshots_are_comparable(self):
        c=self.case('matched');c['sides']['REPORT']['as_of']='2026-10-20T09:00:00-07:00'
        self.assertEqual(investigate(c)['decision'],'MATCH')
    def test_naive_timestamp_rejected(self):
        c=self.case('matched');c['sides']['REPORT']['as_of']='2026-10-20T16:00:00'
        with self.assertRaises(ValueError):investigate(c)
    def test_conflict_requires_abstention(self):
        p=investigate(self.case('conflicting-book-payload'));self.assertEqual(p['decision'],'ABSTAIN')
        self.assertNotIn('BOOK',[e['source'] for e in p['evidence']])
    def test_missing_side_does_not_prove_missing_trade(self):
        p=investigate(self.case('missing-report-evidence'));self.assertEqual(p['decision'],'ABSTAIN')
        self.assertIn('completeness is not established',' '.join(p['unknowns']))
    def test_currency_difference_has_no_converted_loss(self):
        p=investigate(self.case('currency-mismatch'));self.assertIn('CURRENCY_DISAGREEMENT',p['flags'])
        self.assertNotIn('loss',p);self.assertNotIn('converted_notional',p)
    def test_replay_and_order_leave_packet_unchanged(self):
        c=self.case('matched');expected=investigate(c)
        c['events'].reverse();c['events']+=copy.deepcopy(c['events'])
        self.assertEqual(investigate(c),expected)
    def test_unrelated_local_id_is_not_fuzzy_matched(self):
        c=self.case('matched');c['sides']['REPORT']['trade_id']='NOT-IN-SNAPSHOT'
        self.assertEqual(investigate(c)['decision'],'ABSTAIN')
    def test_all_template_envelopes_validate(self):
        for c in sample_cases():
            p=investigate(c);self.assertEqual(validate_answer_envelope(p,baseline_answer(p)),[])
    def test_unknown_evidence_is_rejected(self):
        p=investigate(self.case('amendment-version-gap'));a=baseline_answer(p);a['evidence_ids'].append('E-INVENTED')
        self.assertIn('INCOMPLETE_OR_UNKNOWN_EVIDENCE_IDS',validate_answer_envelope(p,a))
    def test_omitted_fact_is_rejected(self):
        p=investigate(self.case('cancelled-versus-active'));a=baseline_answer(p);a['fact_ids']=[]
        self.assertIn('INCOMPLETE_OR_UNKNOWN_FACT_IDS',validate_answer_envelope(p,a))
    def test_answer_for_a_different_snapshot_is_rejected(self):
        p=investigate(self.case('matched'));a=baseline_answer(p);a['packet_id']='P-OLD'
        self.assertIn('WRONG_PACKET',validate_answer_envelope(p,a))
    def test_abstention_cannot_be_overridden(self):
        p=investigate(self.case('conflicting-book-payload'));a=baseline_answer(p);a['decision']='MATCH'
        self.assertIn('WRONG_DECISION',validate_answer_envelope(p,a))
    def test_automated_trade_repair_is_not_an_allowed_action(self):
        p=investigate(self.case('cancelled-versus-active'));a=baseline_answer(p);a['review_steps']=['Overwrite the report and submit a correction automatically.']
        self.assertIn('UNAPPROVED_REVIEW_STEP',validate_answer_envelope(p,a))
    def test_free_text_truth_is_not_established_by_envelope_checks(self):
        p=investigate(self.case('matched'));a=baseline_answer(p);a['summary']='An invented story about a confirmed operational root cause.'
        # Deliberate test of the evaluator's LIMIT: human semantic review is necessary.
        self.assertEqual(validate_answer_envelope(p,a),[])

if __name__=='__main__':unittest.main()
