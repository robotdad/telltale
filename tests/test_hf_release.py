"""Offline model-bundle integrity and no-upload-by-default checks."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.export_hf import verify_bundle, refresh_materials
from prose_detector.provenance.verify_hf import synthetic_inputs


class HfReleaseTests(unittest.TestCase):
    def fixture(self, root):
        payload = root / 'README.md'; payload.write_bytes(b'Synthetic model-bundle fixture')
        manifest = dict(license='mit',parity_run=True,files={'README.md':{
            'bytes':payload.stat().st_size,'sha256':hashlib.sha256(payload.read_bytes()).hexdigest()}})
        (root/'export-manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
        return manifest

    def test_verify_hash_and_unlisted_text_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.fixture(root)
            self.assertTrue(verify_bundle(root)['verified'])
            (root/'private-human.txt').write_text('PRIVATE SENTINEL',encoding='utf-8')
            with self.assertRaises(ValueError):verify_bundle(root)
            (root/'private-human.txt').unlink()
            (root/'README.md').write_text('changed',encoding='utf-8')
            with self.assertRaises(ValueError):verify_bundle(root)

    def test_manifest_traversal_and_pickle_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);manifest=self.fixture(root)
            (root/'model.pt').write_bytes(b'not safe serialization')
            manifest['files']['model.pt']={'bytes':22,'sha256':hashlib.sha256(b'not safe serialization').hexdigest()}
            (root/'export-manifest.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):verify_bundle(root)
            manifest['files']['../escape']={'bytes':0,'sha256':''}
            (root/'export-manifest.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):verify_bundle(root)

    def test_publish_script_defaults_to_offline_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);manifest=self.fixture(root)
            raw=b'{"passed": true}'
            (root/'parity.json').write_bytes(raw)
            manifest['files']['parity.json']={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
            (root/'export-manifest.json').write_text(json.dumps(manifest))
            result=subprocess.run([sys.executable,str(REPO_ROOT/'release/huggingface/publish.py'),'--bundle',str(root)],capture_output=True,text=True,check=True)
            plan=json.loads(result.stdout)
            self.assertFalse(plan['uploads']);self.assertFalse(plan['creates_repo'])
            self.assertEqual(plan['repo_id'],'robotdad/telltale-ettin-400m-v1')

    def test_card_declares_limitations_and_licenses_without_local_source_paths(self):
        card=(REPO_ROOT/'release/huggingface/README.md').read_text(encoding='utf-8')
        for text in ['license: mit','trust_remote_code=True','0.999836535297546','14/834','previously opened','Batch/padding sensitivity','no human source text']:
            self.assertIn(text,card)
        self.assertNotRegex(card,r'/home/[A-Za-z]')
        self.assertNotIn('C:' + chr(92),card)

    def test_parity_inputs_are_invented_and_cover_short_and_unicode(self):
        inputs=synthetic_inputs()
        self.assertEqual(len(inputs),8)
        self.assertEqual(len(inputs[1].split()),200)
        self.assertEqual(len(inputs[-2].split()),75)
        self.assertIn('😀',inputs[-1])

    def test_presentation_refresh_preserves_inference_files_and_original(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'old';source.mkdir()
            manifest=self.fixture(source)
            for name,payload in [('model.safetensors',b'fixture weights'),('parity.json',b'{"passed":true}'),
                                 ('telltale.json',b'{"cutoff":0.99,"proposed_hub_id":"public/model"}')]:
                (source/name).write_bytes(payload)
                manifest['files'][name]={'bytes':len(payload),'sha256':hashlib.sha256(payload).hexdigest()}
            (source/'export-manifest.json').write_text(json.dumps(manifest))
            old_card=(source/'README.md').read_bytes()
            out=Path(folder)/'new'
            refresh_materials(source,out,source_commit='f'*40)
            self.assertEqual((source/'README.md').read_bytes(),old_card)
            self.assertEqual((source/'model.safetensors').read_bytes(),(out/'model.safetensors').read_bytes())
            self.assertEqual(json.loads((out/'telltale.json').read_text())['cutoff'],.99)
            self.assertTrue(verify_bundle(out)['verified'])


if __name__=='__main__':unittest.main()
