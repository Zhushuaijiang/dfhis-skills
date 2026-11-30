#!/usr/bin/env python3
"""Hospital HTTP workflow. AI fills evidence; this runner never invents approval."""
from __future__ import annotations

import argparse
import csv
from copy import deepcopy
import hashlib
import io
from pathlib import Path
import re
import sys
import uuid
from urllib.parse import urlencode

from runtime import ContractError, no_secrets, output_dir, csv_cell, valid_scope
from online_transport import (Client, Journal, OnlineError, TERMINAL, LOCAL_TERMINAL, require,
    load, save, encode, digest, exclusive_run, server_value)

PROFILE = 'his-qc-integration-online-profile.v1'
CHECKPOINT = 'his-qc-integration-online-run.v1'
CAPABILITIES = 'his-qc-rule-integration.v1'
ACTIONS = {'source_register', 'capture', 'draft', 'review', 'attest', 'validate',
    'compile', 'publish', 'readback', 'rollback_plan', 'rollback'}


def identifier(value, length=32):
    require(isinstance(value, str) and re.fullmatch('[a-f0-9]{' + str(length) + '}', value), 'RESPONSE_IDENTIFIER_INVALID')
    return value


def read_profile(path):
    value = load(path, allow_symlink=True)
    require(isinstance(value, dict) and value.get('contract_version') == PROFILE, 'ONLINE_PROFILE_INVALID')
    require(set(value) <= {'contract_version', 'backend_root', 'hospital_id', 'expected_scope',
        'requested_types', 'credentials', 'allowed_actions', 'allowed_output_root', 'version_label',
        'request_timeout_seconds', 'wait_seconds'}, 'ONLINE_PROFILE_FIELD_INVALID')
    no_secrets(value)
    require(isinstance(value.get('hospital_id'), str) and 0 < len(value['hospital_id']) <= 128, 'HOSPITAL_REQUIRED')
    if value.get('expected_scope') is not None:
        valid_scope(value['expected_scope'])
        require(value['expected_scope']['hospital_id'] == value['hospital_id'], 'PROFILE_HOSPITAL_MISMATCH')
    types = value.get('requested_types')
    require(isinstance(types, list) and 1 <= len(types) <= 64 and all(isinstance(t, dict) and
        set(t) == {'scene', 'quality_type'} and type(t['scene']) is int and t['scene'] in (1, 2)
        and isinstance(t['quality_type'], str) and 0 < len(t['quality_type']) <= 128 for t in types), 'REQUESTED_TYPES_INVALID')
    require(len({(t['scene'], t['quality_type']) for t in types}) == len(types), 'REQUESTED_TYPES_DUPLICATED')
    require(isinstance(value.get('allowed_actions'), list) and all(isinstance(v, str) for v in value['allowed_actions'])
        and set(value['allowed_actions']) <= ACTIONS,
        'ALLOWED_ACTIONS_INVALID')
    actions = set(value['allowed_actions'])
    require('publish' not in actions or 'readback' in actions, 'PUBLISH_REQUIRES_READBACK')
    require('rollback' not in actions or {'rollback_plan', 'readback'} <= actions, 'ROLLBACK_REQUIRES_PLAN_AND_READBACK')
    require('attest' not in actions or isinstance(value.get('credentials'), dict)
        and 'reviewer' in value['credentials'], 'REVIEWER_REFERENCE_REQUIRED')
    label = value.get('version_label')
    require(isinstance(label, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,48}', label), 'VERSION_LABEL_INVALID')
    wait = value.get('wait_seconds', 10)
    require(type(wait) is int and 0 <= wait <= 55, 'WAIT_BUDGET_INVALID')
    return value


class OnlineRun:
    def __init__(self, profile_path, output_path):
        self.profile = read_profile(profile_path)
        self.output = output_dir(self.profile, profile_path, output_path)
        self.path = self.output / 'online-checkpoint.json'
        require(not self.path.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
        self.client = Client(self.profile['backend_root'], self.profile['credentials'],
            timeout=self.profile.get('request_timeout_seconds', 30))
        profile_digest = digest(self.profile)
        if self.path.exists():
            self.state = load(self.path)
            require(self.state.get('contract_version') == CHECKPOINT and
                self.state.get('profile_digest') == profile_digest, 'CHECKPOINT_PROFILE_CHANGED')
        else:
            self.state = {'contract_version': CHECKPOINT, 'profile_digest': profile_digest,
                'run_id': uuid.uuid4().hex, 'hospital_id': self.profile['hospital_id'],
                'credential_refs': deepcopy(self.profile['credentials']), 'actors': {},
                'scope': None, 'binding_epoch': None, 'operations': {}, 'inputs': {},
                'types': {}, 'status': 'created', 'published': False, 'runtime_consumption_verified': False,
                'his_reuse_verified': False, 'his_backfill_verified': False}
        self.validate_checkpoint()
        self.caps = {}
        self.journal = Journal(self.output, self.state, self.client, self.persist,
            self.before_write, wait_seconds=self.profile.get('wait_seconds', 10))

    def validate_checkpoint(self):
        require(self.state.get('hospital_id') == self.profile['hospital_id'] and
            self.state.get('credential_refs') == self.profile['credentials'], 'CHECKPOINT_IDENTITY_CHANGED')
        identifier(self.state.get('run_id'))
        require(isinstance(self.state.get('types'), dict) and isinstance(self.state.get('operations'), dict)
            and isinstance(self.state.get('actors'), dict), 'CHECKPOINT_SHAPE_INVALID')
        for key, value in self.state['types'].items():
            require(key in {str(i) for i in range(len(self.profile['requested_types']))}
                and isinstance(value, dict), 'CHECKPOINT_TYPE_INVALID')
            selected = self.profile['requested_types'][int(key)]
            require(value.get('scene') == selected['scene'] and value.get('quality_type') == selected['quality_type'],
                'CHECKPOINT_TYPE_INVALID')
            identifier(value.get('release_id'))
        for name, summary in self.state['operations'].items():
            require(re.fullmatch(r'[A-Za-z0-9_-]{1,128}', name) and isinstance(summary, dict)
                and summary.get('role') in self.profile['credentials'] and summary.get('action') in ACTIONS
                and summary.get('request_id') == self.request_id(name)
                and summary.get('status') in LOCAL_TERMINAL | {'prepared','outcome_unknown','queued','running'},
                'CHECKPOINT_OPERATION_INVALID')

    def persist(self):
        save(self.path, self.state)

    def connect(self, role='operator'):
        caps = self.client.call('GET', '/capabilities', role=role)
        require(isinstance(caps, dict) and caps.get('contract_version') == CAPABILITIES,
            'BACKEND_CONTRACT_REQUIRED')
        require(caps.get('authenticated_hospital_id') == self.state['hospital_id'], 'AUTHENTICATED_HOSPITAL_MISMATCH')
        actor = caps.get('authenticated_actor_id')
        require(isinstance(actor, str) and re.fullmatch(r'[A-Za-z0-9_.:@/-]{1,128}', actor),
            'AUTHENTICATED_ACTOR_CAPABILITY_REQUIRED')
        previous = self.state['actors'].get(role)
        require(previous is None or actor == previous, 'AUTHENTICATED_ACTOR_CHANGED')
        if role == 'reviewer':
            require(actor != self.state['actors'].get('operator') or caps.get('same_actor_attestation_allowed') is True,
                'INDEPENDENT_REVIEW_PRINCIPAL_REQUIRED')
        self.state['actors'][role] = actor
        require(caps.get('schema_ready') is True and caps.get('supports_request_status') is True
            and caps.get('supports_source_revalidation') is True, 'BACKEND_CAPABILITY_REQUIRED')
        self.caps[role] = caps
        self.persist()
        return caps

    def current_source(self):
        caps = self.connect()
        scope = caps.get('authenticated_scope')
        require(scope is not None and caps.get('source_status') == 'verified', 'SOURCE_REGISTRATION_REQUIRED')
        valid_scope(scope)
        transition = self.state.get('source_transition')
        expected = transition['new_scope'] if transition else self.profile.get('expected_scope')
        require(expected is None or expected == scope, 'EXPECTED_SOURCE_SCOPE_MISMATCH')
        if self.state['scope'] is None:
            self.state['scope'], self.state['binding_epoch'] = scope, caps['binding_epoch']
            self.persist()
        require(self.state['scope'] == scope and self.state['binding_epoch'] == caps.get('binding_epoch'),
            'SOURCE_BINDING_CHANGED')
        return scope

    def before_write(self, action, role, scope):
        require(action in self.profile['allowed_actions'], 'ACTION_NOT_AUTHORIZED_BY_PROFILE')
        caps = self.connect(role)
        require(action in caps.get('operations', []), 'BACKEND_ACTION_REQUIRED')
        if action != 'source_register':
            require(scope == self.state['scope'] == caps.get('authenticated_scope') and
                caps.get('binding_epoch') == self.state['binding_epoch'], 'SOURCE_BINDING_CHANGED')
        if role == 'reviewer':
            require(self.state['actors'].get('operator') != self.state['actors'].get('reviewer')
                or caps.get('same_actor_attestation_allowed') is True,
                'INDEPENDENT_REVIEW_PRINCIPAL_REQUIRED')

    def request_id(self, name):
        return hashlib.sha256((self.state['run_id'] + ':' + name).encode()).hexdigest()

    def step(self, name, action, path, body_factory, *, role='operator', scope=None, method='POST', input_value=None):
        # Review/attestation inputs stay fixed even if their CAS revision changes.
        if input_value is not None:
            previous = self.state['inputs'].get(name)
            value = digest(input_value)
            require(previous is None or previous == value, 'CHECKPOINT_REVIEW_INPUT_CHANGED')
            self.state['inputs'][name] = value
            self.persist()
        target = self.output / 'operations' / (name + '.json')
        require(not target.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
        if target.exists():
            old = load(target)
            require(old['action'] == action and old['path'] == path and old['role'] == role
                and old['method'] == method and old['scope'] == scope, 'CHECKPOINT_INTENT_CHANGED')
            body, intent = old['body'], old['expected_intent']
        else:
            body, intent = body_factory()
            body = {'request_id': self.request_id(name), **body}
        return self.journal.invoke(name, method, path, body, intent, action=action, role=role, scope=scope)

    def recover(self):
        # Read-only recovery may establish that an old publish committed even
        # after the current source binding has changed. Never resend here.
        for name, summary in list(self.state['operations'].items()):
            if summary['status'] not in LOCAL_TERMINAL:
                operation = load(self.output / 'operations' / (name + '.json'))
                if operation['role'] not in self.caps:
                    self.connect(operation['role'])
                self.journal.recover(name, operation)
        self.refresh_flags()

    def refresh_flags(self):
        published = []
        for name, summary in self.state['operations'].items():
            if summary['action'] == 'source_register' and summary['status'] == 'succeeded':
                operation = load(self.output / 'operations' / (name + '.json'))
                result = operation['receipt']['result']
                require(result['scope'] == operation['receipt']['scope'], 'SOURCE_REGISTRATION_RECEIPT_INVALID')
                valid_scope(result['scope'])
                self.state['scope'], self.state['binding_epoch'] = result['scope'], result['binding_epoch']
                self.state['source_transition'] = {'previous_scope': self.state.get('registration_precondition_scope'),
                    'new_scope': result['scope'], 'mode': operation['body']['mode']}
            if summary['action'] in ('publish', 'rollback') and summary['status'] == 'succeeded':
                receipt = load(self.output / 'operations' / (name + '.json'))['receipt']
                require(receipt.get('result', {}).get('published') is True, 'PUBLICATION_RECEIPT_INVALID')
                published.append(receipt['result']['release_id'])
        self.state['published'] = bool(published)
        self.state['published_release_ids'] = sorted(set(published))
        self.persist()

    def register(self, mode):
        caps = self.connect()
        registration = caps.get('source_registration') or {}
        previous_scope = caps.get('authenticated_scope') or registration.get('scope')
        expected = self.profile.get('expected_scope')
        if 'source-register' not in self.state['operations']:
            require(not self.state['types'] and 'capture' not in self.state['operations'], 'SOURCE_TRANSITION_REQUIRES_NEW_RUN')
            require(expected is None or previous_scope == expected, 'EXPECTED_SOURCE_SCOPE_MISMATCH')
            self.state['registration_precondition_scope'] = previous_scope
            self.persist()
        epoch = caps.get('binding_epoch') or registration.get('binding_epoch') or 0
        adapter = caps.get('source_adapter')
        require(isinstance(adapter, dict) and set(adapter) == {'code', 'version'}, 'SOURCE_ADAPTER_CAPABILITY_REQUIRED')
        def body():
            value = {'expected_binding_epoch': epoch, 'mode': mode}
            return value, {**value, 'adapter_code': adapter['code'], 'adapter_version': adapter['version']}
        result = self.step('source-register', 'source_register', '/source-bindings', body,
            input_value={'mode': mode})['result']
        valid_scope(result['scope'])
        require(result['scope']['hospital_id'] == self.state['hospital_id'], 'SOURCE_SCOPE_MISMATCH')
        self.state['scope'], self.state['binding_epoch'] = result['scope'], result['binding_epoch']
        self.state['source_transition'] = {'previous_scope': self.state.get('registration_precondition_scope'),
            'new_scope': result['scope'], 'mode': mode}
        self.state['status'] = 'source_registered'
        self.persist()
        return self.report()

    def prepare(self):
        scope = self.current_source()
        epoch = self.state['binding_epoch']
        requested = self.profile['requested_types']
        def body():
            return ({'expected_scope': scope, 'expected_binding_epoch': epoch, 'requested_types': requested},
                {'expected_binding_epoch': epoch, 'requested_types': requested})
        receipt = self.step('capture', 'capture', '/captures', body, scope=scope)
        capture = receipt['result']
        snapshot_id = identifier(capture['snapshot_id'])
        snapshot = self.client.call('GET', '/snapshots/' + snapshot_id)
        require(snapshot.get('scope') == scope and snapshot.get('snapshot_digest') == capture.get('snapshot_digest')
            and snapshot.get('binding_epoch') == epoch, 'SNAPSHOT_IDENTITY_CHANGED')
        save(self.output / 'snapshot.json', snapshot)
        self.state['snapshot_id'], self.state['snapshot_digest'] = snapshot_id, snapshot['snapshot_digest']
        for index, selected in enumerate(requested):
            key = str(index)
            def draft_body():
                value = {'snapshot_id': snapshot_id, 'snapshot_digest': snapshot['snapshot_digest'], **selected,
                    'version_label': self.profile['version_label'] + '-' + self.state['run_id'][:8],
                    'expected_binding_epoch': epoch}
                return value, value
            draft = self.step('draft-' + key, 'draft', '/drafts', draft_body, scope=scope)['result']
            release_id = identifier(draft['release_id'])
            old = self.state['types'].get(key)
            require(old is None or old['release_id'] == release_id, 'DRAFT_IDENTITY_CHANGED')
            if old is None:
                self.state['types'][key] = {**selected, 'release_id': release_id, 'readback_verified': False}
            self.candidates(key)
        self.state['status'] = 'awaiting_ai_review'
        self.persist()
        return self.report()

    def release(self, key):
        info = self.state['types'][key]
        release = self.client.call('GET', '/releases/' + identifier(info['release_id']))
        require(release.get('scope') == self.state['scope'] and release.get('snapshot_id') == self.state['snapshot_id']
            and release.get('scene') == info['scene'] and release.get('quality_type') == info['quality_type'], 'RELEASE_SCOPE_CHANGED')
        require(isinstance(release.get('items'), list) and release.get('item_count') == len(release['items'])
            and len({r['item_key'] for r in release['items']}) == len(release['items']), 'RELEASE_ITEM_SET_INVALID')
        save(self.output / ('release-' + key + '.json'), release)
        return release

    def candidates(self, key):
        release = self.release(key)
        offset, rows, seen = 0, [], set()
        while True:
            page = self.client.call('GET', '/drafts/' + release['release_id'] + '/match?' + urlencode({'offset': offset, 'limit': 20}))
            require(page.get('release_id') == release['release_id'] and page.get('scope') == release['scope']
                and page.get('draft_revision') == release['draft_revision']
                and page.get('item_count') == release['item_count'], 'CANDIDATE_PAGE_CHANGED')
            values, pagination = page.get('items'), page.get('candidate_page')
            require(isinstance(values, list) and len(values) <= 20 and isinstance(pagination, dict)
                and pagination.get('offset') == offset and pagination.get('limit') == 20, 'CANDIDATE_PAGE_INVALID')
            for item in values:
                require(item['item_key'] not in seen, 'CANDIDATE_ITEM_DUPLICATED')
                seen.add(item['item_key']); rows.append(item)
            next_offset = pagination.get('next_offset')
            if next_offset is None:
                break
            require(type(next_offset) is int and next_offset == offset + 20 and next_offset < release['item_count'], 'CANDIDATE_PAGE_INVALID')
            offset = next_offset
        require(seen == {r['item_key'] for r in release['items']}, 'CANDIDATE_ITEM_SET_INCOMPLETE')
        save(self.output / ('candidates-' + key + '.json'), {'release_id': release['release_id'], 'items': rows})
        template = self.output / ('review-' + key + '.json')
        if not template.exists():
            save(template, {'review_complete': False, 'release_id': release['release_id'],
                'snapshot_digest': release['snapshot_digest'], 'decisions': [
                    {'item_key': r['item_key'], 'coverage': None, 'evidence': [], 'gaps': [], 'atoms': [],
                        'expression': None, 'applicability': None, 'source_policy': None, 'execution_request': None} for r in rows]})
        self.comparison(key, release, rows)

    def comparison(self, key, release, rows):
        revisions = {r['revision_id']:r for r in load(self.output / 'snapshot.json')['revisions']}
        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer)
        writer.writerow(['原项目键', 'HIS项目ID', '原文', '普通分值', '单否标志', '单否分值', '单否等级',
            '原HIS有效分值', '覆盖', '执行', '已映射检查规则', '检索候选_未批准', 'QC默认分_仅参考'])
        for row in rows:
            source = row['source']
            def score(value):
                return 'NULL' if value is None else "'" + str(value)
            refs = (row.get('decision') or {}).get('atoms', [])
            selected = '|'.join(revisions[a['revision_id']]['code'] for a in refs)
            defaults = []
            for candidate in row.get('candidates', []):
                raw = revisions[candidate['revision_id']]['definition'].get('definition', {}).get('raw_qc_rule', {})
                value = raw.get('deduct_score')
                defaults.append(candidate['code'] + ':' + ('NULL' if value is None else str(value)))
            writer.writerow([csv_cell(v) for v in [row['item_key'], source['id'], source['full_criterion'],
                score(source.get('score')), '是' if source.get('veto') else '否', score(source.get('veto_score')),
                source.get('veto_grade'), score(source.get('source_match', {}).get('fenZhi')),
                row.get('coverage'), row.get('execution_gate'), selected,
                '|'.join(c['code'] for c in row.get('candidates', [])), '|'.join(defaults)]])
        from runtime import atomic_write
        atomic_write(self.output / ('comparison-' + key + '.csv'), '\ufeff' + buffer.getvalue())

    def mutation(self, key, action, values, *, role='operator', input_value=None):
        release_id = self.state['types'][key]['release_id']
        name = action + '-' + key
        def body():
            release = self.release(key)
            value = {'expected_binding_epoch': self.state['binding_epoch'],
                'expected_draft_revision': release['draft_revision'], **values(release)}
            return value, {'release_id': release_id, **value}
        return self.step(name, action, '/drafts/' + release_id + '/' +
            {'review':'review', 'attest':'attestations', 'validate':'validate', 'compile':'compile'}[action],
            body, role=role, scope=self.state['scope'], method='PUT' if action == 'review' else 'POST',
            input_value=input_value)['result']

    def continue_run(self):
        self.prepare()  # Recover partially-created multi-type drafts as well.
        self.current_source()
        pending = []
        self.state['pending'], self.state['status'] = [], 'processing'
        self.persist()
        for key, info in self.state['types'].items():
            review = load(self.output / ('review-' + key + '.json'))
            release = self.release(key)
            if review.get('review_complete') is not True:
                pending.append('review-' + key); continue
            require(review.get('release_id') == info['release_id'] and review.get('snapshot_digest') == self.state['snapshot_digest'],
                'REVIEW_SCOPE_MISMATCH')
            decisions = review.get('decisions')
            require(isinstance(decisions, list) and len(decisions) == release['item_count'] and
                {r.get('item_key') for r in decisions} == {r['item_key'] for r in release['items']}, 'REVIEW_ITEM_SET_INVALID')
            self.mutation(key, 'review', lambda _: {'snapshot_digest': self.state['snapshot_digest'], 'decisions': decisions},
                input_value=review)
            release = self.release(key)
            full = [r for r in release['items'] if r['coverage'] == 'full']
            if any(r['decision'].get('execution_request') == 'ready' for r in full):
                attestation_path = self.output / ('attestation-' + key + '.json')
                if not attestation_path.exists():
                    save(attestation_path, {'review_complete': False, 'release_id': info['release_id'],
                        'review_digest': release['review_digest'], 'items': [{'item_key': r['item_key'],
                            'decision_digest': r['decision_digest'], 'approve': None, 'evidence': []} for r in full]})
                attest = load(attestation_path)
                if attest.get('review_complete') is not True or 'reviewer' not in self.profile['credentials']:
                    self.candidates(key)
                    pending.append('independent-attestation-' + key); continue
                require(attest.get('release_id') == info['release_id'] and attest.get('review_digest') == release['review_digest'],
                    'ATTESTATION_REVIEW_CHANGED')
                self.connect('reviewer')
                self.mutation(key, 'attest', lambda r: {'review_digest': r['review_digest'], 'items': attest['items']},
                    role='reviewer', input_value=attest)
            self.mutation(key, 'validate', lambda r: {'review_digest': r['review_digest']})
            self.mutation(key, 'compile', lambda r: {'validation_digest': r['validation_digest']})
            release = self.release(key)
            self.state['types'][key]['compiled_digest'] = release['compiled_digest']
            if 'publish' in self.profile['allowed_actions']:
                self.publish(key)
            self.candidates(key)
        self.refresh_flags()
        self.state['pending'] = pending
        self.state['status'] = ('awaiting_ai_review' if pending else
            'readback_verified' if all(t['readback_verified'] for t in self.state['types'].values()) else 'compiled')
        self.persist()
        return self.report()

    def active(self, key):
        info = self.state['types'][key]
        value = self.client.call('GET', '/active-release?' + urlencode({'scene': info['scene'], 'quality_type': info['quality_type']}))
        require(value.get('scope') == self.state['scope'] and value.get('scene') == info['scene']
            and value.get('quality_type') == info['quality_type'], 'ACTIVE_SCOPE_CHANGED')
        return value

    def publish(self, key):
        release = self.release(key)
        def body():
            current = self.active(key)
            value = {'release_id': release['release_id'], 'expected_binding_epoch': self.state['binding_epoch'],
                'compiled_digest': release['compiled_digest'], 'source_digest': release['compiled_plan']['source_scope_digest'],
                'review_digest': release['review_digest'], 'validation_digest': release['validation_digest'],
                'expected_active_release_id': current['active_release_id'], 'expected_catalog_revision': current['catalog_revision']}
            return value, {**value, 'slot_key': current['slot_key']}
        superseded = []
        for attempt in range(3):
            name = 'publish-' + key + (('-cas-' + str(attempt)) if attempt else '')
            try:
                receipt = self.step(name, 'publish', '/publishes', body, scope=self.state['scope'])
                break
            except OnlineError as exc:
                frozen_path = self.output / 'operations' / (name + '.json')
                if not frozen_path.exists():
                    raise
                frozen = load(frozen_path)
                if (exc.code not in ('CATALOG_REVISION_CONFLICT', 'ACTIVE_RELEASE_CONFLICT')
                        or frozen.get('status') != 'refused' or attempt == 2):
                    raise
                superseded.append(name)
        for previous in superseded:
            self.state.setdefault('superseded_operations', {})[previous] = name
        require(receipt['result'].get('published') is True and receipt['result'].get('release_id') == release['release_id']
            and receipt['result'].get('compiled_digest') == release['compiled_digest'], 'PUBLICATION_RECEIPT_INVALID')
        self.refresh_flags()
        self.verify(key)

    def verify(self, key):
        require('readback' in self.profile['allowed_actions'], 'READBACK_NOT_AUTHORIZED_BY_PROFILE')
        self.state['types'][key]['readback_verified'] = False
        self.state['status'] = 'readback_pending'
        self.persist()
        self.current_source()
        release = self.release(key)
        response = self.client.call('POST', '/releases/' + release['release_id'] + '/verify',
            body_json=encode({'compiled_digest': release['compiled_digest']}))
        current = self.active(key)
        require(response.get('readback_verified') is True and response.get('published') is True
            and response.get('release_id') == release['release_id']
            and response.get('compiled_digest') == release['compiled_digest']
            and current.get('active_release_id') == release['release_id']
            and current.get('entry', {}).get('compiled_digest') == release['compiled_digest'], 'READBACK_MISMATCH')
        reread = self.release(key)
        require(reread['published'] is True and reread['compiled_digest'] == release['compiled_digest']
            and {r['item_key']: digest(r['source']) for r in reread['items']} ==
                {r['item_key']: digest(r['source']) for r in release['items']}, 'READBACK_ITEM_SET_CHANGED')
        self.state['types'][key]['readback_verified'] = True
        save(self.output / ('readback-' + key + '.json'), {'verification': response, 'active': current,
            'item_count': reread['item_count'], 'clinical_evaluated': False})
        self.persist()
        return response

    def rollback_plan(self, release_id, reason_code, reason):
        self.current_source()
        target = self.client.call('GET', '/releases/' + identifier(release_id))
        require(target.get('scope') == self.state['scope'], 'ROLLBACK_SCOPE_MISMATCH')
        require({'scene': target['scene'], 'quality_type': target['quality_type']} in self.profile['requested_types'],
            'ROLLBACK_TYPE_NOT_IN_REQUEST')
        current = self.client.call('GET', '/active-release?' + urlencode({'scene': target['scene'], 'quality_type': target['quality_type']}))
        values = {'release_id': release_id, 'expected_binding_epoch': self.state['binding_epoch'],
            'expected_active_release_id': current['active_release_id'], 'expected_catalog_revision': current['catalog_revision'],
            'reason_code': reason_code, 'reason': reason}
        intent = {**values, 'slot_key': current['slot_key'], 'compiled_digest': target['compiled_digest'],
            'source_digest': target['compiled_plan']['source_scope_digest'], 'review_digest': target['review_digest'],
            'validation_digest': target['validation_digest']}
        result = self.step('rollback-plan', 'rollback_plan', '/rollback-plans', lambda: (values, intent),
            scope=self.state['scope'], input_value={'release_id': release_id, 'reason_code': reason_code, 'reason': reason})
        self.state['rollback_plan_operation_id'] = result['operation_id']
        self.persist()
        return self.report()

    def rollback(self):
        self.current_source()
        for info in self.state['types'].values():
            info['readback_verified'] = False
        self.persist()
        plan = load(self.output / 'operations' / 'rollback-plan.json')['receipt']
        require(plan['status'] == 'succeeded', 'ROLLBACK_PLAN_REQUIRED')
        values = {'plan_operation_id': plan['operation_id'], 'plan_digest': plan['result']['plan_digest']}
        parameters = plan['result']['plan']
        target = self.client.call('GET', '/releases/' + identifier(parameters['release_id']))
        require(target.get('scope') == self.state['scope'] and
            {'scene': target['scene'], 'quality_type': target['quality_type']} in self.profile['requested_types'],
            'ROLLBACK_TYPE_NOT_IN_REQUEST')
        current = self.client.call('GET', '/active-release?' + urlencode({'scene': target['scene'], 'quality_type': target['quality_type']}))
        intent = {**parameters, 'slot_key': current['slot_key'], 'rollback_plan_id': plan['operation_id'],
            'rollback_plan_digest': plan['result']['plan_digest']}
        result = self.step('rollback', 'rollback', '/rollbacks', lambda: (values, intent), scope=self.state['scope'])
        require(result['result'].get('published') is True, 'ROLLBACK_RECEIPT_INVALID')
        self.refresh_flags()
        response = self.client.call('POST', '/releases/' + target['release_id'] + '/verify',
            body_json=encode({'compiled_digest': target['compiled_digest']}))
        after = self.client.call('GET', '/active-release?' + urlencode({'scene': target['scene'], 'quality_type': target['quality_type']}))
        require(response.get('readback_verified') is True and response.get('published') is True
            and response.get('release_id') == target['release_id']
            and response.get('compiled_digest') == target['compiled_digest']
            and after.get('scope') == self.state['scope'] and after.get('active_release_id') == target['release_id']
            and after.get('entry', {}).get('compiled_digest') == target['compiled_digest'], 'READBACK_MISMATCH')
        save(self.output / 'rollback-readback.json', {'verification': response, 'active': after})
        self.refresh_flags()
        self.state['status'] = 'rollback_readback_verified'
        self.persist()
        return self.report()

    def report(self):
        result = {k: deepcopy(self.state[k]) for k in ('run_id', 'status', 'scope', 'binding_epoch', 'published',
            'types', 'runtime_consumption_verified', 'his_reuse_verified', 'his_backfill_verified')}
        result['pending'] = self.state.get('pending', [])
        result['operation_states'] = deepcopy(self.state['operations'])
        if any(op['status'] == 'outcome_unknown' for op in self.state['operations'].values()):
            result['status'] = 'outcome_unknown'
        elif any(op['status'] in ('queued', 'running') for op in self.state['operations'].values()):
            result['status'] = 'operation_pending'
        elif any(op['status'] == 'prepared' for op in self.state['operations'].values()):
            result['status'] = 'prepared'
        elif any(op['status'] != 'succeeded' and self.state['operations'].get(
                self.state.get('superseded_operations', {}).get(name), {}).get('status') != 'succeeded'
                for name, op in self.state['operations'].items()):
            result['status'] = 'operation_refused'
        result['all_requested_readback_verified'] = (len(result['types']) == len(self.profile['requested_types'])
            and all(t['readback_verified'] for t in result['types'].values()))
        if result['published'] and not result['all_requested_readback_verified'] and not result['pending'] and result['status'] not in (
                'outcome_unknown', 'operation_pending', 'prepared', 'operation_refused', 'rollback_readback_verified'):
            result['status'] = 'published_unverified'
        save(self.output / 'online-report.json', result)
        return result


def _run(profile_path, output_path, command='continue', **options):
    # Construct only after acquiring the directory lock, preventing two first
    # invocations from assigning different run IDs to the same output.
    profile = read_profile(profile_path)
    target = output_dir(profile, profile_path, output_path)
    with exclusive_run(target):
        workflow = OnlineRun(profile_path, output_path)
        workflow.connect()
        workflow.recover()
        if command == 'continue' and 'publish' in profile['allowed_actions']:
            require(workflow.caps['operator'].get('supports_atomic_publish') is True
                and workflow.caps['operator'].get('supports_catalog_row_cas') is True,
                'BACKEND_PUBLICATION_CAPABILITY_REQUIRED')
        if command == 'register':
            return workflow.register(options.get('mode', 'reverify'))
        if command == 'prepare':
            return workflow.prepare()
        if command == 'continue':
            return workflow.continue_run()
        if command == 'status':
            return workflow.report()
        if command == 'verify':
            require(bool(workflow.state['types']) and len(workflow.state['types']) == len(profile['requested_types'])
                and workflow.state.get('snapshot_id'), 'ONLINE_PREPARATION_REQUIRED')
            for key in workflow.state['types']:
                workflow.verify(key)
            workflow.state['status'] = 'readback_verified'
            workflow.persist()
            return workflow.report()
        if command == 'rollback-plan':
            return workflow.rollback_plan(options['release_id'], options['reason_code'], options['reason'])
        if command == 'rollback':
            return workflow.rollback()
        raise OnlineError('ONLINE_COMMAND_INVALID')


def run(profile_path, output_path, command='continue', **options):
    try:
        return _run(profile_path, output_path, command, **options)
    except (OnlineError, ContractError):
        raise
    except (KeyError, TypeError, AttributeError, IndexError):
        raise OnlineError('ONLINE_DATA_CONTRACT_INVALID') from None
    except OSError:
        raise OnlineError('LOCAL_RUN_IO_UNAVAILABLE') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('register', 'prepare', 'continue', 'status', 'verify', 'rollback-plan', 'rollback'):
        command = commands.add_parser(name)
        command.add_argument('--profile', required=True)
        command.add_argument('--out', required=True)
        if name == 'register':
            command.add_argument('--mode', choices=['reverify', 'new_generation', 'new_instance'], default='reverify')
        if name == 'rollback-plan':
            command.add_argument('--release-id', required=True)
            command.add_argument('--reason-code', required=True)
            command.add_argument('--reason', required=True)
    args = vars(parser.parse_args(argv))
    try:
        result = run(args.pop('profile'), args.pop('out'), args.pop('command'), **args)
        print(encode(result))
        return 0
    except (OnlineError, ContractError) as exc:
        code = exc.code if isinstance(exc, OnlineError) else str(exc)
        pending = code == 'OPERATION_PENDING'
        print(encode({'status': 'operation_pending' if pending else 'outcome_unknown' if getattr(exc, 'uncertain', False) else 'rejected',
            'code': code, 'runtime_consumption_verified': False}), file=sys.stderr)
        return 3 if getattr(exc, 'uncertain', False) or pending else 2


if __name__ == '__main__':
    raise SystemExit(main())
