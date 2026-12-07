"""Publication privacy and model-card asset regression checks; invented fixtures."""
import json
from pathlib import Path
import tempfile
import unittest

from prose_detector.common.paths import REPO_ROOT
from prose_detector.provenance.publication_privacy import scan, assert_public, check_model_card


class PublicationPrivacyTests(unittest.TestCase):
    def test_private_host_rules_do_not_echo_contents(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); rules=root/'rules.json'
            rules.write_text(json.dumps({'blocked_hostnames':['fixture-node']}))
            tree=root/'bundle';tree.mkdir()
            (tree/'README.md').write_text('Training happened on fixture-node.')
            result=scan(tree,rules_path=rules)
            self.assertEqual(result[0]['category'],'private_host_name')
            self.assertNotIn('fixture-node',json.dumps(result))
            with self.assertRaises(ValueError):assert_public(tree,rules_path=rules)

    def test_personal_path_and_network_rejected_without_private_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for bad in ['/'+'home/'+'fixture-user/models','https://fixture.'+'ts.net', '10.'+'2.3.4']:
                (root/'README.md').write_text(bad)
                self.assertTrue(scan(root))

    def test_card_requires_local_images_and_finished_language(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);card=root/'README.md'
            card.write_text('# Model\n![Logo](logo.png)')
            with self.assertRaises(ValueError):check_model_card(card)
            (root/'logo.png').write_bytes(b'fixture')
            self.assertTrue(check_model_card(card))
            card.write_text('After publication, update this card.')
            with self.assertRaises(ValueError):check_model_card(card)

    def test_model_card_and_current_materials_pass_private_rules(self):
        rules=REPO_ROOT/'local-data/publication-privacy/rules.json'
        result=assert_public(REPO_ROOT/'release/huggingface',rules_path=rules if rules.exists() else None,model_card=True)
        self.assertTrue(result['passed'])
        import struct
        png=(REPO_ROOT/'release/huggingface/telltale.png').read_bytes()
        self.assertEqual(struct.unpack('>II',png[16:24]),(240,64))


if __name__=='__main__':unittest.main()
