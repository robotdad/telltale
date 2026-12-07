import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch,MagicMock
from prose_detector.backend.benchmark import metrics,slices,band,run,file_sha


class BenchmarkMetricsTests(unittest.TestCase):
    def test_200_only_resume_preserves_completed_cell_and_skips_500(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'full').mkdir()
            (root/'documents.jsonl').write_text('',encoding='utf-8')
            (root/'registry.json').write_text('{}',encoding='utf-8')
            (root/'protocol.json').write_text(json.dumps(dict(models=['test-model'],documents_sha256=file_sha(root/'documents.jsonl'),registry_sha256=file_sha(root/'registry.json'))),encoding='utf-8')
            completed=root/'full/test-model-window-200.jsonl';completed.write_text('retained result\n',encoding='utf-8')
            with patch('prose_detector.backend.benchmark.Registry.read',return_value=MagicMock()),patch('prose_detector.backend.benchmark.DetectorBackend') as backend:
                run(root,'full',window_lengths=(200,))
                backend.return_value.analyze.assert_not_called()
            self.assertEqual(completed.read_text(encoding='utf-8'),'retained result\n')
            self.assertFalse((root/'full/test-model-window-500.jsonl').exists())
            self.assertEqual(json.loads((root/'full/progress.json').read_text(encoding='utf-8'))['window_lengths'],[200])

    def test_rejects_invalid_or_duplicate_window_schedule(self):
        for schedule in ((),(100,),(200,200)):
            with self.assertRaises(ValueError):run(Path('unused'),window_lengths=schedule)

    def test_origin_characters_exclude_unlabelled_separator(self):
        row=dict(spans=[dict(origin='human',start=0,end=10),dict(origin='separator',start=10,end=12),dict(origin='ai',start=12,end=22)])
        result=metrics(row,dict(highlights=[dict(start=8,end=17)]))
        self.assertEqual(result['highlighted_human_characters'],2)
        self.assertEqual(result['highlighted_ai_characters'],5)
        self.assertEqual(result['ai_character_recall'],.5)
        self.assertAlmostEqual(result['ai_character_precision'],5/7)

    def test_unsupported_is_not_a_successful_negative(self):
        row=dict(kind='human',split='development',genre='fiction',generator=None,condition='append',copying_status='human_control',
            ai_span_band='0-24',status='unsupported_length',flagged=None,group='one',ai_characters=0,human_characters=5,
            highlighted_ai_characters=0,highlighted_human_characters=0)
        overall=slices([row])[0]
        self.assertEqual(overall['unsupported'],1)
        self.assertEqual(overall['human_documents'],0)
        self.assertIsNone(overall['human_false_flag_rate'])

    def test_span_bands_have_explicit_nonoverlapping_labels(self):
        self.assertEqual([band(n) for n in (0,24,25,49,50,99,100,199,200,499,500)],
            ['0-24','0-24','25-49','25-49','50-99','50-99','100-199','100-199','200-499','200-499','>=500'])


if __name__=='__main__':unittest.main()
