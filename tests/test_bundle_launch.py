"""Consumer launcher checks use invented payloads and a non-model test adapter."""
import hashlib
import json
from pathlib import Path
import subprocess
import socket
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen
from unittest.mock import patch

from prose_detector.backend.bundle import verify_download, load_download


def fixture(root):
    files = {
        'telltale.json': b'{}',
        'model.safetensors': b'invented fixture, not weights',
        'telltale_runtime/__init__.py': (
            'from prose_detector.backend.service import DetectorBackend\n'
            'from tests.test_backend import registry, Adapter\n'
            'def load_detector(directory):\n'
            '    registered=registry()\n'
            '    registered.create=lambda key: Adapter(.7)\n'
            '    return DetectorBackend(registered)\n').encode(),
    }
    records = {}
    for name, body in files.items():
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body)
        records[name]={'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
    (root/'export-manifest.json').write_text(json.dumps({'files':records}),encoding='utf-8')


class BundleLaunchTests(unittest.TestCase):
    def test_documented_serve_command_delivers_app_and_analysis_with_test_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);fixture(root)
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
            process=subprocess.Popen([sys.executable,'-m','prose_detector','backend','api','serve',
                                      '--model-dir',str(root),'--port',str(port)],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            base=f'http://127.0.0.1:{port}'
            try:
                deadline=time.monotonic()+5
                while True:
                    try:
                        with urlopen(base+'/health',timeout=.3) as response:
                            self.assertEqual(json.load(response)['status'],'ok')
                        break
                    except OSError:
                        if time.monotonic()>deadline or process.poll() is not None:
                            self.fail('Consumer launch did not serve HTTP')
                        time.sleep(.05)
                with urlopen(base) as response:self.assertIn(b'Telltale',response.read())
                request={'text':' '.join(['invented']*200),'model_ids':['a-v1']}
                with urlopen(Request(base+'/v1/analyze',data=json.dumps(request).encode(),
                                     headers={'Content-Type':'application/json'})) as response:
                    self.assertIn('a-v1',json.load(response)['results'])
            finally:
                process.terminate();process.wait(timeout=5)

    def test_download_metadata_allowed_but_tampered_payload_never_imported(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);fixture(root)
            cache=root/'.cache/huggingface/download';cache.mkdir(parents=True)
            (cache/'file.metadata').write_text('Download metadata',encoding='utf-8')
            (root/'.gitattributes').write_text('*.safetensors -text',encoding='utf-8')
            self.assertEqual(verify_download(root),root.resolve())
            (root/'model.safetensors').write_bytes(b'changed')
            with patch('prose_detector.backend.bundle.importlib.import_module') as imported:
                with self.assertRaisesRegex(ValueError,'integrity'):load_download(root)
                imported.assert_not_called()

    def test_unknown_file_and_escaping_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);fixture(root)
            (root/'extra.py').write_text('not reviewed',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Unexpected'):verify_download(root)
            (root/'export-manifest.json').write_text(json.dumps({'files':{'../escape':{}}}),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Unsafe'):verify_download(root)

    def test_documented_cli_loads_download_without_registry_or_gpu(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);fixture(root)
            result=subprocess.run([sys.executable,'-m','prose_detector','backend','api','models',
                                   '--model-dir',str(root)],capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(result.stdout)[0]['id'],'a-v1')
            result=subprocess.run([sys.executable,'-m','prose_detector','backend','api','models',
                                   '--model-dir',str(root),'--cache',str(root/'cache.sqlite')],
                                  capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('only supported with --registry',result.stderr)


if __name__ == '__main__':unittest.main()
