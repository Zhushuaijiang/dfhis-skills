import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import manage_skill


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.skill = self.base / 'source'
        self.skill.mkdir()
        (self.skill / 'SKILL.md').write_text('---\nname: synthetic\ndescription: Synthetic test\n---\nTest')

    def test_package_manifest_matches_and_excludes_unlisted_site_files(self):
        (self.skill / 'profile-private.json').write_text('{"site":"do-not-ship"}')
        (self.skill / 'assets').mkdir()
        (self.skill / 'assets' / 'hospital-private.json').write_text('{"site":"do-not-ship"}')
        (self.skill / '__pycache__').mkdir()
        (self.skill / '__pycache__' / 'cached.py').write_text('do not ship')
        target = self.base / 'pack.zip'
        result = manage_skill.package(self.skill, target)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), 2)
            manifest = json.loads(archive.read(manage_skill.NAME + '/package-manifest.json'))
            for entry in manifest['files']:
                content = archive.read(manage_skill.NAME + '/' + entry['path'])
                self.assertEqual(manage_skill.digest(content), entry['sha256'])
        self.assertFalse(result['live_backend_implemented'])

    def test_registration_is_idempotent_and_uses_same_source(self):
        a, b = self.base / 'agents', self.base / 'codex'
        manage_skill.install(self.skill, a, b)
        manage_skill.install(self.skill, a, b)
        self.assertEqual((a / manage_skill.NAME).resolve(), self.skill.resolve())
        self.assertEqual((b / manage_skill.NAME).resolve(), self.skill.resolve())

    def test_real_site_values_cannot_replace_synthetic_package_example(self):
        (self.skill/'assets').mkdir()
        (self.skill/'assets'/'online-profile.synthetic.json').write_text(json.dumps({
            'hospital_id':'H-REAL-SITE', 'backend_root':'http://hospital.internal',
            'credentials':{'operator':'SYNTHETIC-DO-NOT-SHIP-SECRET'}}))
        with self.assertRaisesRegex(ValueError,'PACKAGE_EXAMPLE_NOT_SYNTHETIC'):
            manage_skill.package(self.skill,self.base/'pack.zip')
        self.assertFalse((self.base/'pack.zip').exists())

    def test_existing_other_skill_rejects_before_any_registration(self):
        a, b = self.base / 'agents', self.base / 'codex'
        existing = b / manage_skill.NAME
        existing.mkdir(parents=True)
        (existing / 'keep.txt').write_text('preserve')
        with self.assertRaises(ValueError):
            manage_skill.install(self.skill, a, b)
        self.assertFalse((a / manage_skill.NAME).exists())
        self.assertEqual((existing / 'keep.txt').read_text(), 'preserve')

    def test_packaging_inside_skill_is_rejected(self):
        with self.assertRaises(ValueError):
            manage_skill.package(self.skill, self.skill / 'pack.zip')


if __name__ == '__main__':
    unittest.main()
