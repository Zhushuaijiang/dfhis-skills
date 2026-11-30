#!/usr/bin/env python3
"""Package or register this portable skill without copying site data."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import zipfile
from urllib.parse import urlsplit

NAME = 'his-qc-rule-integration'
VERSION = '0.4.0-etl-v3'
PACKAGE_FILES = {
    'SKILL.md', 'agents/openai.yaml',
    'assets/online-profile.synthetic.json', 'assets/profile.example.json', 'assets/snapshot.example.json',
    'references/ai-matching.md', 'references/backend-contract.md', 'references/data-contract.md',
    'references/data-model.md', 'references/implementation-contract.md', 'references/online-workflow.md',
    'references/registered-programs.md', 'references/etl-v3-rollout.md', 'references/runbook.md', 'scripts/manage_skill.py', 'scripts/runtime.py',
    'scripts/online.py', 'scripts/online_transport.py', 'scripts/test_manage_skill.py',
    'scripts/test_runtime.py', 'scripts/test_online.py',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_example(name, data):
    if not name.startswith('assets/'):
        return
    try:
        value = json.loads(data)
        if name == 'assets/online-profile.synthetic.json':
            valid = (value['hospital_id'] == 'H-SYNTHETIC' and
                urlsplit(value['backend_root']).hostname.endswith('.invalid') and
                all(isinstance(v,str) and re.fullmatch(r'env:[A-Z][A-Z0-9_]{0,127}', v)
                    for v in value['credentials'].values()))
        else:
            valid = value['scope']['hospital_id'] == 'hospital-demo' and value['scope']['source_instance_id'] == 'his-source-demo'
            if name == 'assets/snapshot.example.json':
                valid = valid and value.get('synthetic') is True
        if not valid:
            raise ValueError()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError('PACKAGE_EXAMPLE_NOT_SYNTHETIC') from None


def skill_files(root):
    files = []
    for entry in root.rglob('*'):
        if not entry.is_file() or entry.is_symlink():
            continue
        rel = entry.relative_to(root)
        if any(part.startswith('.') or part in ('__pycache__', 'node_modules', 'output', 'outputs') for part in rel.parts):
            continue
        allowed = rel.as_posix() in PACKAGE_FILES
        if allowed:
            data = entry.read_bytes()
            verify_example(rel.as_posix(), data)
            files.append((rel.as_posix(), data))
    return sorted(files)


def package(root, target):
    root = root.expanduser().resolve()
    target = target.expanduser().resolve()
    if target == root or root in target.parents:
        raise ValueError('PACKAGE_OUTPUT_MUST_BE_OUTSIDE_SKILL')
    files = skill_files(root)
    if not any(name == 'SKILL.md' for name, _ in files):
        raise ValueError('SKILL_ENTRY_MISSING')
    online_included = {'scripts/online.py', 'scripts/online_transport.py', 'scripts/runtime.py'} <= {name for name, _ in files}
    manifest = {
        'contract_version': 'his-qc-skill-package.v1', 'name': NAME, 'version': VERSION,
        'implementation_stage': 'resumable_online_client' if online_included else 'offline_reference',
        'online_client_included': online_included,
        'required_backend_contract': 'his-qc-rule-integration.v1',
        'requires_backend_capability_probe': True,
        'live_deployment_verified': False,
        'live_backend_implemented': False,
        'files': [{'path': name, 'sha256': digest(data), 'bytes': len(data)} for name, data in files],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.tmp')
    try:
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files + [('package-manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2).encode())]:
                info = zipfile.ZipInfo(NAME + '/' + name, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None:
                raise ValueError('PACKAGE_CRC_FAILED')
            for name, data in files:
                if digest(archive.read(NAME + '/' + name)) != digest(data):
                    raise ValueError('PACKAGE_CONTENT_CHANGED')
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return {'status': 'packaged', 'path': str(target), 'sha256': digest(target.read_bytes()), 'files': len(files), 'live_backend_implemented': False}


def install(root, agents_root, codex_root):
    root = root.expanduser().resolve()
    destinations = [agents_root.expanduser().absolute() / NAME, codex_root.expanduser().absolute() / NAME]
    # Validate every target before any registration. Never replace another skill.
    for target in destinations:
        if (target.exists() or target.is_symlink()) and target.resolve() != root:
            raise ValueError('EXISTING_SKILL_NOT_THIS_PACKAGE: ' + str(target))
    created = []
    try:
        for target in destinations:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_symlink():
                target.symlink_to(root, target_is_directory=True)
                created.append(target)
    except Exception:
        for target in created:
            if target.is_symlink() and target.resolve() == root:
                target.unlink()
        raise
    return {'status': 'registered', 'source': str(root), 'paths': [str(p) for p in destinations], 'same_source': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    pack = sub.add_parser('package')
    pack.add_argument('--out', type=Path, required=True)
    register = sub.add_parser('install')
    register.add_argument('--agents-root', type=Path, default=Path.home() / '.agents' / 'skills')
    register.add_argument('--codex-root', type=Path, default=Path.home() / '.codex' / 'skills')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    result = package(root, args.out) if args.action == 'package' else install(root, args.agents_root, args.codex_root)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
