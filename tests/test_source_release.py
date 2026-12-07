"""Source export selection must not broaden into historical/private directories."""
import unittest
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from prose_detector.provenance.source_release import build, matches


class SourceSelectionTests(unittest.TestCase):
    def test_directory_boundaries(self):
        self.assertTrue(matches('docs/REPRODUCING.md', 'docs/*.md'))
        self.assertFalse(matches('docs/history/old.md', 'docs/*.md'))
        self.assertFalse(matches('local-data/README.md', 'docs/*.md'))

    def test_recursive_package_and_not_private_data(self):
        self.assertTrue(matches('prose_detector/__main__.py', 'prose_detector/**/*.py'))
        self.assertTrue(matches('prose_detector/backend/scanner.py', 'prose_detector/**/*.py'))
        self.assertFalse(matches('prose_detector/backend/cache.sqlite', 'prose_detector/**/*.py'))
        self.assertTrue(matches('release/huggingface/third-party/LICENSE-ETTIN.txt', 'release/huggingface/**/*'))

    def test_snapshot_preserves_brief_bytes_and_excludes_dirty_files_and_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            brief=root/'datasets/generated/briefs/fixture.md'
            brief.parent.mkdir(parents=True)
            original=b'Frozen brief with [literal](link).\r\n'
            brief.write_bytes(original)
            (root/'README.md').write_text('[Private record](omitted.md)\n',encoding='utf-8')
            policy=root/'policy.json'
            policy.write_text(json.dumps({'include':['README.md','datasets/generated/briefs/**/*']}),encoding='utf-8')
            def git(*args):
                result=subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True)
                if result.returncode:
                    raise RuntimeError(result.stderr)
            git('init');git('config','core.autocrlf','false');git('add','.')
            git('-c','user.name=Fixture','-c','user.email=fixture@example.org','commit','-m','Fixture')
            brief.write_bytes(b'Uncommitted edit')
            (root/'private.txt').write_text('Untracked fixture',encoding='utf-8')
            out=root/'release-staging/snapshot'
            result=build(root,out,policy)
            self.assertTrue(result['privacy_passed'])
            self.assertEqual((out/brief.relative_to(root)).read_bytes(),original)
            self.assertFalse((out/'.git').exists())
            self.assertFalse((out/'private.txt').exists())
            manifest=json.loads((out/'SOURCE-MANIFEST.json').read_text(encoding='utf-8'))
            record=next(r for r in manifest['files'] if r['path']==brief.relative_to(root).as_posix())
            self.assertEqual(record['sha256'],hashlib.sha256(original).hexdigest())
            self.assertFalse(record['publication_view'])
            self.assertNotIn('](omitted.md)',(out/'README.md').read_text(encoding='utf-8'))
            with self.assertRaises(FileExistsError):build(root,out,policy)
            (root/'README.md').write_text('http://'+'10.'+'2.3.4',encoding='utf-8')
            git('add','README.md')
            git('-c','user.name=Fixture','-c','user.email=fixture@example.org','commit','-m','Private fixture')
            rejected=root/'release-staging/rejected'
            with self.assertRaises(ValueError):build(root,rejected,policy)
            self.assertFalse((rejected/'SOURCE-MANIFEST.json').exists())


if __name__ == '__main__':
    unittest.main()
