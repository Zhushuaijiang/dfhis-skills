import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from switch_release import compare, load_plan
from verify_offline_package import verify_package


def package(directory, *, apple_double=False, crlf=False):
    root = Path(directory) / 'release-test'
    (root / 'images').mkdir(parents=True)
    image = b'verified-image-bytes'
    image_sha = hashlib.sha256(image).hexdigest()
    (root / 'images' / 'his-agent-arm64.tar.gz').write_bytes(image)
    (root / 'images' / 'SHA256SUMS').write_text(image_sha + '  his-agent-arm64.tar.gz\n')
    services = [{'service': name, 'tag': name + ':test', 'id': 'sha256:' + 'a' * 64, 'architecture': 'arm64'}
        for name in ('qc-server', 'medqc-etl', 'compose-init', 'platform-server', 'qc-web-vue3', 'postgres', 'redis')]
    manifest = {'packageVersion': 'test', 'services': services,
        'imageArchive': {'path': 'images/his-agent-arm64.tar.gz', 'size': len(image), 'sha256': image_sha}}
    (root / 'BUILD-MANIFEST.json').write_text(json.dumps(manifest))
    (root / 'load-images.sh').write_bytes(b'#!/bin/sh\nexit 0\n' if not crlf else b'#!/bin/sh\r\nexit 0\r\n')
    if apple_double:
        (root / '._bad').write_bytes(b'bad')
    archive = Path(directory) / 'package.tar.gz'
    with tarfile.open(archive, 'w:gz') as output:
        output.add(root, arcname='release-test')
    return archive


class OfflinePackageTests(unittest.TestCase):
    def test_valid_package(self):
        with tempfile.TemporaryDirectory() as directory:
            result = verify_package(package(directory))
            self.assertTrue(result['offlinePackageVerified'])
            self.assertEqual(result['imageCount'], 7)

    def test_apple_double_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                verify_package(package(directory, apple_double=True))

    def test_crlf_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                verify_package(package(directory, crlf=True))


class SwitchTests(unittest.TestCase):
    def test_example_plan(self):
        plan = load_plan(Path(__file__).resolve().parents[1] / 'references' / 'switch-plan.example.json')
        self.assertEqual(plan['database'], 'medqc')
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / 'bad.json'
            bad.write_text(json.dumps({'releaseId': 'bad', 'operationsRoot': '/tmp/x', 'targets': {'unknown': {}}}))
            with self.assertRaises(ValueError):
                load_plan(bad)

    def test_aliases_allow_only_current_container_id(self):
        before = {'Image': 'old', 'Config': {'Env': [], 'Entrypoint': [], 'Cmd': [], 'WorkingDir': '/app',
            'User': 'app', 'ExposedPorts': {}, 'Volumes': {}, 'StopSignal': ''},
            'HostConfig': {}, 'Mounts': [], 'NetworkSettings': {'Networks': {'net': {
                'NetworkID': 'n', 'IPAMConfig': None, 'Aliases': ['qc-server', 'old']}}}}
        after = dict(before)
        after['Image'] = 'new'
        after['Id'] = 'newid'
        after['NetworkSettings'] = {'Networks': {'net': {
            'NetworkID': 'n', 'IPAMConfig': None, 'Aliases': ['newid', 'old', 'qc-server']}}}
        compare(before, after, 'new')
        after['NetworkSettings']['Networks']['net']['Aliases'].pop()
        with self.assertRaises(AssertionError):
            compare(before, after, 'new')


if __name__ == '__main__':
    unittest.main()
