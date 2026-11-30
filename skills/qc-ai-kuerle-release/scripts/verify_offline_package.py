#!/usr/bin/env python3
"""Validate a Kuerle offline package without assuming a particular release tag."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile


def sha256_stream(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(8 * 1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def verify_package(package, expected_sha=None):
    package = Path(package)
    with package.open('rb') as stream:
        outer_sha = sha256_stream(stream)
    if expected_sha is not None and outer_sha != expected_sha:
        raise ValueError(f'Outer SHA256 mismatch: {outer_sha}')
    manifest = None
    checksum_text = None
    image = None
    members = set()
    count = 0
    with tarfile.open(package, 'r:gz') as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or (len(path.parts) < 2 and not member.isdir()):
                raise ValueError('Unsafe package path: ' + member.name)
            if member.issym() or member.islnk():
                raise ValueError('Links are not allowed: ' + member.name)
            if member.name in members:
                raise ValueError('Duplicate package entry: ' + member.name)
            members.add(member.name)
            if any(part.startswith('._') or part == '__pycache__' for part in path.parts):
                raise ValueError('Cache or AppleDouble entry: ' + member.name)
            if path.name == '.env':
                raise ValueError('Real environment file is not allowed')
            count += 1
            if path.name == 'BUILD-MANIFEST.json':
                if manifest is not None:
                    raise ValueError('Multiple build manifests')
                manifest = json.load(archive.extractfile(member))
            elif path.name == 'SHA256SUMS' and path.parent.name == 'images':
                checksum_text = archive.extractfile(member).read().decode()
            elif path.name == 'his-agent-arm64.tar.gz':
                if image is not None:
                    raise ValueError('Multiple image archives')
                image = {'sha256': sha256_stream(archive.extractfile(member)), 'size': member.size}
            if member.isfile() and path.suffix == '.sh' and b'\r' in archive.extractfile(member).read():
                raise ValueError('Shell script is not LF: ' + member.name)
    if not isinstance(manifest, dict) or not isinstance(manifest.get('services'), list):
        raise ValueError('Missing build manifest or services')
    services = manifest['services']
    if len(services) != 7 or len({row.get('service') for row in services}) != 7:
        raise ValueError('Expected seven distinct services')
    if any(not row.get('tag') or not row.get('id', '').startswith('sha256:') or row.get('architecture') != 'arm64' for row in services):
        raise ValueError('Invalid image identity or architecture')
    expected = manifest.get('imageArchive') or {}
    if not image or image['sha256'] != expected.get('sha256') or image['size'] != expected.get('size'):
        raise ValueError('Image archive does not match manifest')
    if checksum_text != image['sha256'] + '  his-agent-arm64.tar.gz\n':
        raise ValueError('Image archive checksum file mismatch')
    return {'offlinePackageVerified': True, 'outerSha256': outer_sha,
        'size': package.stat().st_size, 'memberCount': count,
        'imageCount': len(services), 'packageVersion': manifest.get('packageVersion'),
        'verificationBoundary': 'structure_and_hashes_only; docker_load_and_business_acceptance_required'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package')
    parser.add_argument('--sha256', dest='expected_sha')
    args = parser.parse_args()
    print(json.dumps(verify_package(args.package, args.expected_sha), ensure_ascii=False))


if __name__ == '__main__':
    main()
