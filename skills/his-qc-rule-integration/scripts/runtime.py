#!/usr/bin/env python3
"""HIS/QC integration commands; direct database access is never used.

run --profile profile.json --snapshot snapshot.json --out run-dir [--review review.json]
creates a source import, candidate comparison, review template and dry-run plan.
An AI tool supplies evidence-bound review decisions; similarity never approves.
publish --bundle bundle.json reports backend_required, never success.
online uses the authenticated hospital HTTP workflow with durable receipts.
JSON score values are emitted as decimal strings so source precision is retained.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from decimal import Decimal, InvalidOperation

PROFILE = 'his-qc-integration-profile.v1'
SNAPSHOT = 'his-qc-integration-snapshot.v1'
REVIEW = 'his-qc-rule-review.v1'
BUNDLE = 'his-qc-integration-bundle.v1'
SCOPE_KEYS = ('hospital_id', 'source_instance_id', 'source_generation', 'adapter_code', 'adapter_version')
COVERAGE = {'full', 'partial', 'unmapped', 'conflict', 'manual'}
SECRET_KEYS = {'password', 'passwd', 'secret', 'token', 'api_key', 'apikey', 'authorization', 'cookie'}


class ContractError(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise ContractError(code)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'JSON_DUPLICATE_KEY')
        result[key] = value
    return result


def load(path):
    def constant(_):
        raise ContractError('JSON_NONFINITE_NUMBER')
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_pairs,
                          parse_float=Decimal, parse_constant=constant)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ContractError('INPUT_NOT_READABLE_JSON') from None


def _canonical(value):
    if isinstance(value, Decimal):
        require(value.is_finite(), 'JSON_NONFINITE_NUMBER')
        return {'$decimal': format(value, 'f')}
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return value


def digest(value):
    encoded = json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def text_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def no_secrets(value):
    if isinstance(value, dict):
        for key, item in value.items():
            require(str(key).lower() not in SECRET_KEYS, 'INLINE_CREDENTIAL_FORBIDDEN')
            no_secrets(item)
    elif isinstance(value, list):
        for item in value:
            no_secrets(item)


def reject_source_markers(value):
    """Reserve our numeric tag so an input object cannot impersonate a number."""
    if isinstance(value, dict):
        require('$decimal' not in value, 'RESERVED_SOURCE_MARKER')
        for item in value.values():
            reject_source_markers(item)
    elif isinstance(value, list):
        for item in value:
            reject_source_markers(item)


def valid_scope(scope):
    require(isinstance(scope, dict) and set(scope) == set(SCOPE_KEYS), 'SCOPE_REQUIRED')
    for key in SCOPE_KEYS:
        if key == 'source_generation':
            require(type(scope[key]) is int and scope[key] >= 1, 'SOURCE_GENERATION_INVALID')
        else:
            require(isinstance(scope[key], str) and 0 < len(scope[key]) <= 128
                    and scope[key] == scope[key].strip(), 'SCOPE_IDENTIFIER_INVALID')
    return scope


def decimal_value(value):
    if value is None:
        return None
    require(not isinstance(value, bool), 'SCORE_INVALID')
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ContractError('SCORE_INVALID') from None
    require(number.is_finite() and number >= 0, 'SCORE_INVALID')
    result = format(number, 'f')
    return result.rstrip('0').rstrip('.') if '.' in result else result


def required_string(value, code, limit=10000):
    require(isinstance(value, str) and bool(value.strip()) and len(value) <= limit, code)
    return value


def item_key(item):
    return digest([item['scene'], item['type_id'], item['group_id'], item['id']])


def normalize_rule(raw, origin='global', hospital_id=None):
    require(isinstance(raw, dict), 'QC_RULE_INVALID')
    code = required_string(raw.get('code', raw.get('qc_point_code')), 'QC_CODE_REQUIRED', 128).strip()
    prompt = raw.get('prompt', raw.get('llm_prompt_explanation')) or ''
    require(isinstance(prompt, str), 'QC_PROMPT_INVALID')
    enabled = raw.get('enabled', raw.get('is_enabled'))
    require(type(enabled) is bool, 'QC_ENABLEMENT_INVALID')
    origin = raw.get('origin', origin)
    require(origin in ('global', 'hospital'), 'QC_ORIGIN_INVALID')
    owners = [raw[k] for k in ('owner_hospital_id', 'originHospitalId') if raw.get(k) is not None]
    if origin == 'hospital':
        require(owners and all(owner == hospital_id for owner in owners), 'LOCAL_RULE_OWNER_MISMATCH')
        provenance = raw.get('supplementalProvenance') or {}
        require(not isinstance(provenance, dict) or provenance.get('hospitalId', hospital_id) == hospital_id,
                'LOCAL_RULE_OWNER_MISMATCH')
    else:
        require(not owners, 'GLOBAL_RULE_HAS_HOSPITAL_OWNER')
    rule = {'code': code, 'name': required_string(raw.get('name', raw.get('qc_point_name')), 'QC_NAME_REQUIRED'),
            'prompt': prompt, 'enabled': enabled, 'origin': origin,
            'owner_hospital_id': hospital_id if origin == 'hospital' else None,
            'doc_type': raw.get('doc_type') or '', 'conditions': raw.get('conditions', raw.get('rule_conditions')) or '',
            'actions': raw.get('actions', raw.get('rule_actions')) or '',
            'executor': raw.get('executor') or None,
            'rule_definition': raw.get('rule_definition', raw.get('definition')) or '',
            'rule_version': raw.get('rule_version', raw.get('version')) or '',
            # Bind every declared source/program/executor field, including future
            # extension fields, rather than allowing an omitted field to drift.
            'source_definition': _canonical(raw),
            'default_score': decimal_value(raw.get('default_score', raw.get('deduct_score')))}
    rule = _canonical(rule)
    rule['prompt_digest'] = text_digest(prompt)
    rule['definition_digest'] = digest(rule)
    return rule


def raw_his_items(source, requested):
    """Adapt an explicitly scoped capture; no identity is inferred from a profile."""
    config = source.get('hisConfiguration')
    require(isinstance(config, dict) and requested, 'RAW_SNAPSHOT_REQUIRES_ADAPTER_AND_TYPES')
    tables = ['blzk_zhikonglx', 'blzk_pingfenfl', 'blzk_pingfenxm']
    require(all(isinstance(config.get(name), list) for name in tables), 'RAW_SOURCE_INCOMPLETE')
    types = {row['zhikonglxid']: row for row in config[tables[0]]}
    cats = {row['pingfenflid']: row for row in config[tables[1]]}
    require(len(types) == len(config[tables[0]]) and len(cats) == len(config[tables[1]]), 'RAW_DUPLICATE_ID')
    values = []
    for selected in requested:
        current = selected['quality_type']; seen = set()
        while True:
            require(current not in seen and current in types, 'SHARED_TYPE_CYCLE_OR_MISSING')
            seen.add(current); row = types[current]
            require(row.get('zuofeibz') == 0, 'QUALITY_TYPE_UNAVAILABLE')
            if not row.get('gongxiangzklxid'):
                break
            current = row['gongxiangzklxid']
        # Validate the full diagnostic chain above, then select definitions
        # exactly once as the native DFHIS provider does (B33).
        requested_row = types[selected['quality_type']]
        definition = requested_row.get('gongxiangzklxid') or selected['quality_type']
        for item in config[tables[2]]:
            cat = cats.get(item.get('pingfenflid'))
            if (not cat or cat.get('zuofeibz') not in (None, 0) or cat.get('zhikonglxid') != definition
                    or item.get('zuofeibz') != 0 or item.get('jiafenbz') == 1):
                continue
            parent = cats.get(cat.get('shangjipfflid')) or {}
            values.append({'id': item['pingfenxmid'], 'scene': selected['scene'], 'type_id': selected['quality_type'],
                           'definition_type_id': definition, 'group_id': str(cat.get('pingfenfzbh') or ''),
                           'text': item['pingfenxmnr'], 'score': item.get('fenzhi'), 'veto_score': item.get('danxiangfjfz'),
                           'veto': item.get('danxiangfjbz') == 1, 'category': cat.get('pingfenflmc') or '',
                           'category_requirements': cat.get('jianchayq') or '', 'parent_requirements': parent.get('jianchayq') or '',
                           'score_remark': item.get('pingfensm') or '', 'native_rule_id': item.get('pingfengzid') or ''})
    return values


def normalize(source, profile):
    require(isinstance(source, dict), 'SNAPSHOT_INVALID')
    # Deliberately reject historical captures with no authoritative scope.
    valid_scope(source.get('scope'))
    require(source['scope'] == profile['scope'], 'SNAPSHOT_SCOPE_MISMATCH')
    no_secrets(source)
    reject_source_markers(source)
    requested = profile.get('requested_types', [])
    require(isinstance(requested, list), 'REQUESTED_TYPES_INVALID')
    for selected in requested:
        require(isinstance(selected, dict) and type(selected.get('scene')) is int and selected['scene'] in (1, 2)
                and isinstance(selected.get('quality_type'), str) and selected['quality_type'], 'REQUESTED_TYPES_INVALID')
    require(len({(r['scene'], r['quality_type']) for r in requested}) == len(requested), 'REQUESTED_TYPES_DUPLICATE')
    values = source.get('his_items')
    if values is None:
        values = raw_his_items(source, requested)
    require(isinstance(values, list) and 0 < len(values) <= 10000, 'HIS_ITEM_SET_INVALID')
    items = []
    for raw in values:
        require(isinstance(raw, dict), 'HIS_ITEM_INVALID')
        type_id = required_string(raw.get('type_id'), 'HIS_TYPE_REQUIRED', 128)
        scenes = [r['scene'] for r in requested if r['quality_type'] == type_id]
        scene = raw.get('scene', scenes[0] if len(scenes) == 1 else None)
        require(type(scene) is int and scene in (1, 2), 'HIS_SCENE_REQUIRED')
        if requested:
            require((scene, type_id) in {(r['scene'], r['quality_type']) for r in requested}, 'ITEM_OUTSIDE_REQUESTED_SCOPE')
        veto = raw.get('veto', False)
        require(type(veto) is bool, 'VETO_INVALID')
        item = {**raw, 'id': required_string(raw.get('id'), 'HIS_ID_REQUIRED', 128), 'scene': scene,
                'type_id': type_id, 'group_id': required_string(raw.get('group_id'), 'HIS_GROUP_REQUIRED', 128),
                'text': required_string(raw.get('text'), 'HIS_TEXT_REQUIRED'), 'score': decimal_value(raw.get('score')),
                'veto_score': decimal_value(raw.get('veto_score')), 'veto': veto}
        item['effective_score'] = item['veto_score'] if veto else item['score']
        # Preserve unknown source-extension numeric types in a round-trippable
        # tagged form before any bundle digest is computed.
        item = _canonical(item)
        item['item_key'] = item_key(item); items.append(item)
    require(len({r['item_key'] for r in items}) == len(items), 'HIS_ITEM_DUPLICATE')
    values = source.get('qc_rules', source.get('qcRules'))
    require(isinstance(values, list) and values, 'QC_RULE_SET_INVALID')
    rules = [normalize_rule(r, hospital_id=source['scope']['hospital_id']) for r in values]
    catalog = source.get('catalog') or {}
    rules.extend(normalize_rule(r, 'hospital', source['scope']['hospital_id']) for r in catalog.get('hospitalLocalRules', []))
    require(len({r['code'] for r in rules}) == len(rules), 'QC_CODE_DUPLICATE')
    return {'contract_version': SNAPSHOT, 'scope': source['scope'], 'his_items': items, 'qc_rules': rules,
            'snapshot_digest': digest(source), 'requested_types': requested}


def candidates(item, rules):
    def tokens(text):
        value = re.sub(r'[^\w\u4e00-\u9fff]', '', text.lower())
        return {value[i:i + 2] for i in range(len(value) - 1)}
    target = tokens(item['text']); ranked = []
    for rule in rules:
        other = tokens(rule['name']); overlap = len(target & other)
        if overlap:
            ranked.append((overlap / max(1, len(target | other)), rule))
    return [{'code': r['code'], 'name': r['name'], 'enabled': r['enabled'], 'definition_digest': r['definition_digest'],
             'prompt_digest': r['prompt_digest'], 'similarity': round(score, 4), 'approval': 'candidate_only'}
            for score, r in sorted(ranked, key=lambda x: (-x[0], x[1]['code']))[:5]]


def review_template(snapshot):
    return {'contract_version': REVIEW, 'scope': snapshot['scope'], 'snapshot_digest': snapshot['snapshot_digest'],
            'semantic_author': 'ai', 'decisions': [
                {'item_key': r['item_key'], 'coverage': 'unmapped', 'rule_refs': [],
                 'evidence': ['尚未完成语义审核；相似度不构成批准依据'],
                 'applicability': {'state': 'unresolved', 'conditions': []}}
                for r in snapshot['his_items']]}


def validate_review(review, snapshot):
    require(isinstance(review, dict) and review.get('contract_version') == REVIEW, 'REVIEW_CONTRACT_INVALID')
    require(review.get('scope') == snapshot['scope'], 'REVIEW_SCOPE_MISMATCH')
    require(review.get('snapshot_digest') == snapshot['snapshot_digest'], 'REVIEW_SNAPSHOT_CHANGED')
    require(review.get('semantic_author') == 'ai', 'REVIEW_AUTHOR_REQUIRED')
    rows = review.get('decisions'); require(isinstance(rows, list), 'REVIEW_DECISIONS_REQUIRED')
    by_item = {r['item_key']: r for r in snapshot['his_items']}; by_rule = {r['code']: r for r in snapshot['qc_rules']}
    require(len(rows) == len(by_item) and len({r.get('item_key') for r in rows if isinstance(r, dict)}) == len(rows),
            'REVIEW_ITEM_SET_INVALID')
    decisions = []
    for raw in rows:
        require(isinstance(raw, dict) and raw.get('item_key') in by_item, 'REVIEW_UNKNOWN_ITEM')
        state = raw.get('coverage'); require(state in COVERAGE, 'REVIEW_COVERAGE_INVALID')
        evidence = raw.get('evidence')
        require(isinstance(evidence, list) and evidence and all(isinstance(z, str) and z.strip() for z in evidence), 'REVIEW_EVIDENCE_REQUIRED')
        applicability = raw.get('applicability')
        require(isinstance(applicability, dict) and applicability.get('state') in ('verified', 'unresolved')
                and isinstance(applicability.get('conditions'), list)
                and all(isinstance(z, str) and z.strip() for z in applicability['conditions']), 'REVIEW_APPLICABILITY_INVALID')
        refs = raw.get('rule_refs'); require(isinstance(refs, list), 'REVIEW_RULE_REFS_REQUIRED')
        require(len({r.get('code') for r in refs if isinstance(r, dict)}) == len(refs), 'REVIEW_RULE_DUPLICATE')
        selected = []
        for ref in refs:
            require(isinstance(ref, dict) and ref.get('code') in by_rule, 'REVIEW_UNKNOWN_QC_CODE')
            rule = by_rule[ref['code']]
            require(ref.get('definition_digest') == rule['definition_digest']
                    and ref.get('prompt_digest') == rule['prompt_digest'], 'REVIEW_QC_DEFINITION_CHANGED')
            selected.append(rule)
        if state == 'full':
            require(selected and applicability['state'] == 'verified' and applicability['conditions'], 'FULL_MAPPING_PREREQUISITES_MISSING')
        # Review is semantic evidence, never a clinical pass/fail or publication authority.
        decision = {'item_key': raw['item_key'], 'coverage': state, 'rule_refs': refs, 'evidence': evidence,
                    'applicability': applicability, 'score_policy': 'his_original', 'clinical_status': 'not_evaluated',
                    'execution_gate': 'ready_candidate' if state == 'full' and all(r['enabled'] and (r['prompt'] or r['executor']) for r in selected) else 'blocked',
                    'scoring_gate': 'native_score_present' if by_item[raw['item_key']]['effective_score'] is not None else 'pending_his_score',
                    'e2e_verified': False}
        decisions.append(decision)
    return decisions


def atomic_write(path, value):
    require(not path.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
    data = value.encode('utf-8') if isinstance(value, str) else value
    if path.exists() and path.read_bytes() == data:
        return
    fd, temp = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def write_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False,
                                  default=lambda z: format(z, 'f') if isinstance(z, Decimal) else None) + '\n')


def csv_cell(value):
    if isinstance(value, str) and value and (value[:1] in '=+-@\t\r' or value.isdigit() and len(value) > 15):
        return "'" + value
    return value


def output_dir(profile, profile_path, requested):
    allowed = required_string(profile.get('allowed_output_root'), 'OUTPUT_ROOT_REQUIRED')
    root = Path(allowed).expanduser()
    root = (Path(profile_path).resolve().parent / root).resolve() if not root.is_absolute() else root.resolve()
    target = Path(requested).expanduser().resolve()
    require(target != root and root in target.parents, 'OUTPUT_OUTSIDE_ALLOWED_ROOT')
    target.mkdir(parents=True, exist_ok=True)
    return target


def run(profile_path, snapshot_path, out_path, review_path=None):
    profile = load(profile_path); require(isinstance(profile, dict) and profile.get('contract_version') == PROFILE, 'PROFILE_CONTRACT_INVALID')
    no_secrets(profile); valid_scope(profile.get('scope'))
    snapshot = normalize(load(snapshot_path), profile)
    output = output_dir(profile, profile_path, out_path)
    checkpoint = output / 'checkpoint.json'
    run_key = digest({'profile': profile, 'snapshot_digest': snapshot['snapshot_digest']})
    previous = load(checkpoint) if checkpoint.exists() else {}
    if previous:
        require(previous.get('run_key') == run_key, 'CHECKPOINT_INPUT_CHANGED')
    review = load(review_path) if review_path else None
    if review is None and previous.get('review_digest') is not None:
        accepted = output / 'accepted-review.json'
        require(accepted.is_file() and not accepted.is_symlink(), 'CHECKPOINT_REVIEW_MISSING')
        review = load(accepted)
        require(digest(review) == previous['review_digest'], 'CHECKPOINT_REVIEW_CHANGED')
    decisions = validate_review(review, snapshot) if review else None
    lookup = {r['item_key']: r for r in decisions or []}
    comparison = [{'item_key': r['item_key'], 'his_id': r['id'], 'scene': r['scene'], 'type_id': r['type_id'],
                   'group_id': r['group_id'], 'his_text': r['text'], 'his_score': r['effective_score'],
                   'coverage': lookup.get(r['item_key'], {}).get('coverage', 'unmapped'),
                   'clinical_status': 'not_evaluated', 'candidates': candidates(r, snapshot['qc_rules'])}
                  for r in snapshot['his_items']]
    write_json(output / 'imported-snapshot.json', snapshot)
    write_json(output / 'comparison.json', comparison)
    if not (output / 'review-template.json').exists():
        write_json(output / 'review-template.json', review_template(snapshot))
    if review is not None:
        write_json(output / 'accepted-review.json', review)
    buffer = io.StringIO(newline=''); writer = csv.writer(buffer)
    writer.writerow(['项目键', 'HIS项目ID', '场景', '原质控类型', '评分组', 'HIS检查内容', 'HIS原计分值', '覆盖关系', '检索候选_未批准'])
    for r in comparison:
        writer.writerow([csv_cell(z) for z in [r['item_key'], r['his_id'], r['scene'], r['type_id'], r['group_id'], r['his_text'],
                         r['his_score'], r['coverage'], '；'.join(z['code'] for z in r['candidates'])]])
    atomic_write(output / 'comparison.csv', '\ufeff' + buffer.getvalue())
    bundle = None
    if decisions is not None:
        bundle = {'contract_version': BUNDLE, 'scope': snapshot['scope'], 'snapshot_digest': snapshot['snapshot_digest'],
                  'review_digest': digest(review), 'requested_types': snapshot['requested_types'],
                  'his_items': snapshot['his_items'], 'mapping_items': decisions,
                  'qc_revisions': [r for r in snapshot['qc_rules'] if r['code'] in {z['code'] for d in decisions for z in d['rule_refs']}],
                  'semantic_author': 'ai', 'clinical_e2e_verified': False, 'mode': 'offline_reference'}
        bundle['content_digest'] = digest(bundle)
        write_json(output / 'release-bundle.json', bundle)
    plan = {'contract_version': 'his-qc-integration-publish-plan.v1', 'scope': snapshot['scope'],
            'run_key': run_key, 'snapshot_digest': snapshot['snapshot_digest'], 'mode': 'dry_run',
            'status': 'backend_required' if bundle else 'awaiting_ai_review', 'published': False,
            'bundle_digest': bundle['content_digest'] if bundle else None,
            'required_backend_features': ['immutable_revisions', 'source_revalidation', 'atomic_catalog_cas',
                                          'full_contract_validation', 'idempotent_publish', 'readback_receipt'],
            'clinical_e2e_verified': False}
    write_json(output / 'publish-plan.json', plan)
    write_json(checkpoint, {'run_key': run_key, 'snapshot_digest': snapshot['snapshot_digest'],
                            'review_digest': digest(review) if review else None, 'status': plan['status'], 'published': False})
    atomic_write(output / 'report.md', '# HIS 与 qc-ai 规则整合离线报告\n\n'
                 + f"HIS项目 {len(comparison)} 项；QC定义 {len(snapshot['qc_rules'])} 条。\n\n"
                 + ('已收到绑定本次输入的AI语义审查。\n\n' if decisions else '等待AI工具填写review-template.json；候选不会自动批准。\n\n')
                 + '候选匹配、语义覆盖、配置可执行、临床判断与正式回填分别核验。当前未做临床/E2E验收。\n\n'
                 + '当前仅生成离线导入资料、对照和发布计划；六表及原子发布后端尚需实现，未执行线上发布或写库。\n')
    return plan


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == ['online']:
        from online import main as online_main
        return online_main(arguments[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('run')
    for name in ('profile', 'snapshot', 'out'):
        command.add_argument('--' + name, required=True)
    command.add_argument('--review')
    command = commands.add_parser('publish')
    command.add_argument('--bundle', required=True)
    commands.add_parser('online', help='Resumable hospital HTTP workflow; use online --help')
    args = parser.parse_args(arguments)
    try:
        if args.command == 'publish':
            bundle = load(args.bundle)
            require(bundle.get('contract_version') == BUNDLE, 'BUNDLE_CONTRACT_INVALID')
            original = dict(bundle); expected = original.pop('content_digest', None)
            require(expected == digest(original), 'BUNDLE_CHANGED')
            print(json.dumps({'status': 'backend_required', 'published': False,
                              'reason': 'Offline bundles are not server-authoritative; use online after capability probing.'}))
            return 4
        result = run(args.profile, args.snapshot, args.out, args.review)
        print(json.dumps({'status': result['status'], 'published': False, 'run_key': result['run_key']}, ensure_ascii=False))
        return 0
    except ContractError as exc:
        print(json.dumps({'status': 'rejected', 'code': str(exc), 'published': False}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
