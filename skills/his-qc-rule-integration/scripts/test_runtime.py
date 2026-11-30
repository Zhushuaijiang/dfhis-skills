#!/usr/bin/env python3
"""Contract tests with synthetic configuration; no hospital network or database."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

import runtime


SCOPE = {'hospital_id': 'example-hospital-a', 'source_instance_id': 'example-his-prod',
         'source_generation': 1, 'adapter_code': 'synthetic-his', 'adapter_version': '1'}


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.profile = {'contract_version': runtime.PROFILE, 'scope': SCOPE,
                        'allowed_output_root': str(self.root / 'outputs'),
                        'requested_types': [{'scene': 1, 'quality_type': 'outpatient'}]}
        self.source = {'contract_version': runtime.SNAPSHOT, 'scope': SCOPE,
                       'his_items': [
                           {'id': 'item-name', 'scene': 1, 'type_id': 'outpatient', 'group_id': 'general',
                            'text': 'Synthetic name field is required', 'score': '0.150000', 'veto': False},
                           {'id': 'item-veto', 'scene': 1, 'type_id': 'outpatient', 'group_id': 'general',
                            'text': 'Synthetic veto condition', 'score': None, 'veto_score': '0', 'veto': True},
                       ], 'qc_rules': [
                           {'code': 'EXAMPLE-CHECK', 'name': 'Synthetic name field is required',
                            'prompt': 'Check the supplied synthetic name field, return unknown if unavailable.',
                            'enabled': True, 'default_score': '2.20'},
                       ]}
        self.profile_path = self.write('profile.json', self.profile)
        self.source_path = self.write('snapshot.json', self.source)
        self.out = self.root / 'outputs' / 'run-one'

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value, ensure_ascii=False))
        return path

    def execute(self, review=None, out=None):
        return runtime.run(self.profile_path, self.source_path, out or self.out, review)

    def review(self):
        self.execute()
        return runtime.load(self.out / 'review-template.json')

    def full_review(self):
        result = self.review()
        imported = runtime.load(self.out / 'imported-snapshot.json')
        rule = imported['qc_rules'][0]
        result['decisions'][0].update(
            coverage='full', rule_refs=[{k: rule[k] for k in ('code', 'definition_digest', 'prompt_digest')}],
            evidence=['Both definitions require the same synthetic field; no extra threshold is applied.'],
            applicability={'state': 'verified', 'conditions': ['Synthetic outpatient scope has been checked.']})
        return result

    def rejects(self, code, operation):
        with self.assertRaisesRegex(runtime.ContractError, '^' + code + '$'):
            operation()

    def test_repeated_run_is_deterministic_and_never_publishes(self):
        first = self.execute()
        files = {p.name: p.read_bytes() for p in self.out.iterdir()}
        second = self.execute()
        self.assertEqual(first, second)
        self.assertEqual(files, {p.name: p.read_bytes() for p in self.out.iterdir()})
        self.assertEqual(first['status'], 'awaiting_ai_review')
        self.assertFalse(first['published'])
        self.assertFalse((self.out / 'release-bundle.json').exists())

    def test_wrong_hospital_or_source_is_rejected(self):
        for key, value in [('hospital_id', 'example-hospital-b'), ('source_instance_id', 'example-his-test'),
                           ('source_generation', 2)]:
            source = copy.deepcopy(self.source); source['scope'][key] = value
            self.write('snapshot.json', source)
            self.rejects('SNAPSHOT_SCOPE_MISMATCH', self.execute)

    def test_missing_scope_cannot_be_manufactured_from_profile(self):
        source = copy.deepcopy(self.source); source.pop('scope')
        self.write('snapshot.json', source)
        self.rejects('SCOPE_REQUIRED', self.execute)

    def test_review_digest_and_source_change_reject_old_decisions(self):
        review = self.full_review(); review_path = self.write('review.json', review)
        changed = copy.deepcopy(self.source); changed['his_items'][0]['text'] += ' changed'
        self.write('snapshot.json', changed)
        self.rejects('REVIEW_SNAPSHOT_CHANGED', lambda: self.execute(review_path, self.root / 'outputs' / 'new-run'))

    def test_tampered_qc_definition_reference_is_rejected(self):
        review = self.full_review(); review['decisions'][0]['rule_refs'][0]['prompt_digest'] = '0' * 64
        self.rejects('REVIEW_QC_DEFINITION_CHANGED', lambda: self.execute(self.write('review.json', review)))

    def test_unknown_qc_reference_is_rejected(self):
        review = self.full_review(); review['decisions'][0]['rule_refs'][0]['code'] = 'NONEXISTENT'
        self.rejects('REVIEW_UNKNOWN_QC_CODE', lambda: self.execute(self.write('review.json', review)))

    def test_full_mapping_needs_evidence_and_applicability(self):
        review = self.full_review(); review['decisions'][0]['applicability']['state'] = 'unresolved'
        self.rejects('FULL_MAPPING_PREREQUISITES_MISSING', lambda: self.execute(self.write('review.json', review)))
        review = self.full_review(); review['decisions'][0]['evidence'] = []
        self.rejects('REVIEW_EVIDENCE_REQUIRED', lambda: self.execute(self.write('review.json', review)))

    def test_partial_never_becomes_full_or_clinical_pass(self):
        review = self.full_review(); review['decisions'][0]['coverage'] = 'partial'
        plan = self.execute(self.write('review.json', review))
        bundle = runtime.load(self.out / 'release-bundle.json')
        item = bundle['mapping_items'][0]
        self.assertEqual(item['coverage'], 'partial')
        self.assertEqual(item['execution_gate'], 'blocked')
        self.assertEqual(item['clinical_status'], 'not_evaluated')
        self.assertFalse(plan['published'])

    def test_unknown_score_and_zero_veto_are_distinct(self):
        self.execute()
        rows = runtime.load(self.out / 'imported-snapshot.json')['his_items']
        self.assertEqual(rows[0]['effective_score'], '0.15')
        self.assertIsNone(rows[1]['score'])
        self.assertEqual(rows[1]['effective_score'], '0')

    def test_duplicate_keys_nan_and_infinite_numbers_are_rejected(self):
        path = self.root / 'bad.json'
        for source, code in [(' {"a":1,"a":2}', 'JSON_DUPLICATE_KEY'),
                             ('{"a":NaN}', 'JSON_NONFINITE_NUMBER'),
                             ('{"a":Infinity}', 'JSON_NONFINITE_NUMBER')]:
            path.write_text(source)
            self.rejects(code, lambda: runtime.load(path))

    def test_stale_checkpoint_and_output_escape_are_rejected(self):
        self.execute()
        changed = copy.deepcopy(self.source); changed['his_items'][0]['score'] = '0.3'
        self.write('snapshot.json', changed)
        self.rejects('CHECKPOINT_INPUT_CHANGED', self.execute)
        self.rejects('OUTPUT_OUTSIDE_ALLOWED_ROOT', lambda: self.execute(out=self.root / 'elsewhere'))

    def test_cross_hospital_review_rejected(self):
        review = self.full_review(); review['scope']['hospital_id'] = 'different-hospital'
        self.rejects('REVIEW_SCOPE_MISMATCH', lambda: self.execute(self.write('review.json', review)))

    def test_edited_review_template_is_not_overwritten(self):
        review = self.full_review(); path = self.out / 'review-template.json'
        path.write_text(json.dumps(review)); before = path.read_bytes()
        self.execute(path)
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue((self.out / 'accepted-review.json').exists())

    def test_inline_credentials_rejected_without_echoing_value(self):
        profile = copy.deepcopy(self.profile); profile['password'] = 'SYNTHETIC-DO-NOT-ECHO'
        self.write('profile.json', profile)
        self.rejects('INLINE_CREDENTIAL_FORBIDDEN', self.execute)

    def test_publish_reports_backend_required_and_detects_tampering(self):
        self.execute(self.write('review.json', self.full_review()))
        path = self.out / 'release-bundle.json'
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            self.assertEqual(runtime.main(['publish', '--bundle', str(path)]), 4)
        self.assertEqual(json.loads(capture.getvalue())['status'], 'backend_required')
        bundle = runtime.load(path); bundle['semantic_author'] = 'tampered'
        path.write_text(json.dumps(bundle))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runtime.main(['publish', '--bundle', str(path)]), 2)

    def test_formula_text_is_not_executable_in_csv(self):
        source = copy.deepcopy(self.source); source['his_items'][0]['text'] = '=SYNTHETIC()'
        self.write('snapshot.json', source); self.execute()
        self.assertIn("'=SYNTHETIC()", (self.out / 'comparison.csv').read_text(encoding='utf-8-sig'))

    def test_local_rule_requires_explicit_matching_hospital(self):
        for origin_field in ('catalog', 'canonical'):
            for owner in (None, 'other-hospital'):
                source = copy.deepcopy(self.source)
                rule = {'code': 'LOCAL-EXAMPLE', 'name': 'Synthetic local rule', 'prompt': 'Synthetic.', 'enabled': True}
                if owner is not None:
                    rule['owner_hospital_id'] = owner
                if origin_field == 'catalog':
                    source['catalog'] = {'hospitalLocalRules': [rule]}
                else:
                    rule['origin'] = 'hospital'; source['qc_rules'].append(rule)
                self.write('snapshot.json', source)
                self.rejects('LOCAL_RULE_OWNER_MISMATCH', self.execute)
        source = copy.deepcopy(self.source)
        source['catalog'] = {'hospitalLocalRules': [dict(rule, owner_hospital_id=SCOPE['hospital_id'])]}
        self.write('snapshot.json', source)
        self.execute()

    def test_missing_score_does_not_block_check_capability(self):
        source = copy.deepcopy(self.source); source['his_items'][0]['score'] = None
        self.write('snapshot.json', source)
        review = self.full_review()
        self.execute(self.write('review.json', review))
        item = runtime.load(self.out / 'release-bundle.json')['mapping_items'][0]
        self.assertEqual(item['execution_gate'], 'ready_candidate')
        self.assertEqual(item['scoring_gate'], 'pending_his_score')
        self.assertEqual(item['clinical_status'], 'not_evaluated')

    def test_rule_digest_binds_program_and_source_fields(self):
        rule = copy.deepcopy(self.source['qc_rules'][0])
        original = runtime.normalize_rule(rule)['definition_digest']
        for key, value in [('rule_definition', '{"required":true}'), ('sourcePolicy', {'complete': True}),
                           ('executor', {'version': 2, 'threshold': 24})]:
            changed = dict(rule); changed[key] = value
            self.assertNotEqual(original, runtime.normalize_rule(changed)['definition_digest'])

    def test_resume_recovers_verified_review_without_state_regression(self):
        self.execute(self.write('review.json', self.full_review()))
        original = (self.out / 'release-bundle.json').read_bytes()
        plan = self.execute()
        self.assertEqual(plan['status'], 'backend_required')
        self.assertEqual(original, (self.out / 'release-bundle.json').read_bytes())
        self.assertEqual(runtime.load(self.out / 'checkpoint.json')['status'], 'backend_required')

    def test_resume_rejects_missing_or_changed_accepted_review(self):
        self.execute(self.write('review.json', self.full_review()))
        path = self.out / 'accepted-review.json'
        accepted = runtime.load(path); accepted['decisions'][0]['evidence'] = ['changed']
        path.write_text(json.dumps(accepted))
        self.rejects('CHECKPOINT_REVIEW_CHANGED', self.execute)
        path.unlink()
        self.rejects('CHECKPOINT_REVIEW_MISSING', self.execute)

    def test_real_json_decimal_qc_values_roundtrip_and_publish_plan(self):
        source = copy.deepcopy(self.source)
        source['his_items'][0]['score'] = 0.15
        source['his_items'][0]['source_extension'] = {'category_limit': 0.15}
        source['qc_rules'][0]['default_score'] = 0.15
        source['qc_rules'][0]['executor'] = {'version': '1', 'threshold': 0.15}
        self.write('snapshot.json', source)
        self.execute(self.write('review.json', self.full_review()))
        path = self.out / 'release-bundle.json'
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(runtime.main(['publish', '--bundle', str(path)]), 4)
        original = path.read_bytes()
        self.assertEqual(self.execute()['status'], 'backend_required')
        self.assertEqual(path.read_bytes(), original)

    def test_explicitly_scoped_raw_capture_retains_requested_shared_type(self):
        raw = {'scope': SCOPE, 'hisConfiguration': {
            'blzk_zhikonglx': [{'zhikonglxid': 'outpatient', 'gongxiangzklxid': 'shared', 'zuofeibz': 0},
                               {'zhikonglxid': 'shared', 'gongxiangzklxid': '', 'zuofeibz': 0}],
            'blzk_pingfenfl': [{'pingfenflid': 'category', 'zhikonglxid': 'shared', 'zuofeibz': 0,
                               'pingfenfzbh': 'general'}],
            'blzk_pingfenxm': [{'pingfenxmid': 'raw-example', 'pingfenflid': 'category', 'zuofeibz': 0,
                               'pingfenxmnr': 'Synthetic rule from raw capture', 'fenzhi': 0.15}],
        }, 'qcRules': [{'qc_point_code': 'RAW-QC', 'qc_point_name': 'Synthetic raw QC',
                       'llm_prompt_explanation': 'Synthetic prompt.', 'is_enabled': True}]}
        self.write('snapshot.json', raw)
        self.execute()
        item = runtime.load(self.out / 'imported-snapshot.json')['his_items'][0]
        self.assertEqual(item['type_id'], 'outpatient')
        self.assertEqual(item['definition_type_id'], 'shared')
        self.assertEqual(item['effective_score'], '0.15')

    def test_shared_type_cycle_is_rejected(self):
        raw = {'scope': SCOPE, 'hisConfiguration': {
            'blzk_zhikonglx': [{'zhikonglxid': 'outpatient', 'gongxiangzklxid': 'outpatient', 'zuofeibz': 0}],
            'blzk_pingfenfl': [], 'blzk_pingfenxm': []}, 'qcRules': self.source['qc_rules']}
        self.write('snapshot.json', raw)
        self.rejects('SHARED_TYPE_CYCLE_OR_MISSING', self.execute)

    def test_raw_shared_chain_selects_single_native_hop(self):
        raw = {'hisConfiguration': {
            'blzk_zhikonglx': [
                {'zhikonglxid': 'A', 'gongxiangzklxid': 'B', 'zuofeibz': 0},
                {'zhikonglxid': 'B', 'gongxiangzklxid': 'C', 'zuofeibz': 0},
                {'zhikonglxid': 'C', 'gongxiangzklxid': '', 'zuofeibz': 0}],
            'blzk_pingfenfl': [{'pingfenflid': code, 'zhikonglxid': code, 'zuofeibz': 0} for code in ('B', 'C')],
            'blzk_pingfenxm': [{'pingfenxmid': code, 'pingfenflid': code, 'zuofeibz': 0,
                'pingfenxmnr': 'Synthetic ' + code, 'fenzhi': 0.15} for code in ('B', 'C')]}}
        items = runtime.raw_his_items(raw, [{'quality_type': 'A', 'scene': 1}])
        self.assertEqual([item['id'] for item in items], ['B'])
        self.assertEqual(items[0]['type_id'], 'A')
        self.assertEqual(items[0]['definition_type_id'], 'B')

    def test_source_cannot_impersonate_decimal_fingerprint_tag(self):
        source = copy.deepcopy(self.source)
        source['qc_rules'][0]['executor'] = {'threshold': {'$decimal': '0.15'}}
        self.write('snapshot.json', source)
        self.rejects('RESERVED_SOURCE_MARKER', self.execute)

    def test_inline_credentials_inside_source_arrays_are_rejected(self):
        source = copy.deepcopy(self.source)
        source['qc_rules'][0]['executor'] = {'password': 'SYNTHETIC-DO-NOT-ECHO'}
        self.write('snapshot.json', source)
        self.rejects('INLINE_CREDENTIAL_FORBIDDEN', self.execute)


if __name__ == '__main__':
    unittest.main()
