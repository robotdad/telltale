"""Check migration invariants without running acquisition or GPU workloads."""
import importlib.util
import json
import os
from pathlib import Path
import unittest
from prose_detector.common.paths import CONFIG_DIR, REPO_ROOT, STUDY_ROOT, source_path
from prose_detector.generation.prompts import render_length_v1


class ProjectLayoutTests(unittest.TestCase):
    def test_existing_study_path_is_retained(self):
        legacy=REPO_ROOT.parent.parent/'projects/literary-harness/initial-study'
        expected=Path(os.environ.get('PROSE_DETECTOR_STUDY_ROOT',legacy if legacy.is_dir() else REPO_ROOT/'local-data/study'))
        self.assertEqual(STUDY_ROOT,expected.resolve())

    def test_all_registered_entry_modules_exist(self):
        commands=json.loads((REPO_ROOT/'prose_detector/commands.json').read_text())
        for group in commands.values():
            for entry in group.values():
                self.assertIsNotNone(importlib.util.find_spec(entry['module']))

    def test_configuration_and_source_hash_locations(self):
        self.assertTrue((CONFIG_DIR/'study_v3.json').is_file())
        self.assertEqual(source_path('decoder_classifier.py').parent.name,'models')

    def test_recorded_generation_prompt_is_unchanged(self):
        self.assertEqual(render_length_v1('Brief.'),'Write approximately 1050 words. Return only the requested prose. Do not use tools.\n\nBrief.')


if __name__=='__main__':unittest.main()
