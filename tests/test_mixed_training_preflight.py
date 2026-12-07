import unittest

from prose_detector.training.mixed_preflight import human_groups,assign_weights,assemble,view_locator,window_id


class MixedPreflightTests(unittest.TestCase):
    def test_tail_and_sentence_windows_sharing_a_start_have_distinct_ids(self):
        self.assertNotEqual(window_id('one',dict(word_start=0,word_end=200)),window_id('one',dict(word_start=0,word_end=210)))

    def test_natural_form_locator_retains_unicode_codepoint_and_utf16_coordinates(self):
        text='A poem \U0001f600\nsecond line'
        locator=view_locator(text,'poetry')
        self.assertEqual(locator['end'],len(text))
        self.assertEqual(locator['end_utf16'],len(text)+1)

    def test_shared_author_across_collections_blocks_only_training_members(self):
        old=[dict(excerpt_id='old',authors=['Example, Alice'],document_id='doc:old',work_id='work:old',leakage_group='g:old',split='internal_test')]
        new=[dict(unit_id='new',authors=['Alice Example'],document_id='doc:new',work_id='work:new',group='g:new',split='train')]
        groups,conflicts=human_groups(old,new)
        self.assertEqual(groups['old'],groups['new'])
        self.assertEqual(conflicts[0]['training_units'],['new'])

    def test_loss_balances_classes_and_does_not_reward_extra_sibling_rows(self):
        rows=[dict(label=0,cohort='old_human',genre='fiction',group='h',source_unit='h')]
        for source in ('a','b','b','b'):
            rows.append(dict(label=1,cohort='original_ai',genre='fiction',generator='one',condition='base',group=source,source_unit=source))
        assign_weights(rows,False)
        self.assertAlmostEqual(rows[0]['weight'],sum(r['weight'] for r in rows[1:]))
        self.assertAlmostEqual(rows[1]['weight'],sum(r['weight'] for r in rows[2:]))

    def test_assembly_keeps_separator_outside_labelled_text(self):
        anchor=dict(text='Human anchor',before='Before',after='After')
        body,spans=assemble(anchor,'infill','New text')
        self.assertEqual(body,'Before\n\nNew text\n\nAfter')
        self.assertEqual([body[s['start']:s['end']] for s in spans],['Before','New text','After'])
        self.assertEqual([s['origin'] for s in spans],['human','ai','human'])


if __name__=='__main__':unittest.main()
