import tempfile
from pathlib import Path
import unittest
import random

from prose_detector.review.mixed_copying import tokens,exact,near_jobs,edit_distance


class CopyingTest(unittest.TestCase):
    def test_deferred_native_whole_distance_matches_python(self):
        comparisons={}
        for i,(a,b) in enumerate([('a b c','a x c'),('','some text'),('one two three four five six seven eight nine ten eleven twelve','one two three four five six seven eight nine ten eleven twelve')]):
            normal,_,_=exact(a,b)
            deferred,at,bt=exact(a,b,defer_whole=True)
            comparisons[str(i)]=(deferred,at,bt)
            deferred['expected_distance']=normal['whole_span_edit_distance']
        with tempfile.TemporaryDirectory() as tmp:near_jobs(comparisons,Path(tmp))
        for result,_,_ in comparisons.values():
            self.assertEqual(result['whole_span_edit_distance'],result['expected_distance'])

    def test_normalization_keeps_apostrophes_and_maps_original_coordinates(self):
        text='Ｆｕｌｌ ﬃ Straße can’t e\u0301'
        result=tokens(text)
        self.assertEqual([t['word'] for t in result],['full','ffi','strasse',"can't",'é'])
        self.assertEqual(text[result[1]['start']:result[1]['end']],'ﬃ')
        self.assertEqual(text[result[-1]['start']:result[-1]['end']],'e\u0301')

    def test_overlapping_and_repeated_exact_runs_count_covered_words_once(self):
        reference=' '.join('word'+str(i) for i in range(16))
        result,_,_=exact(reference,reference+' '+reference)
        self.assertEqual(result['longest_exact_words'],16)
        self.assertEqual(result['reference_coverage_8'],1)
        self.assertEqual(result['output_coverage_8'],1)
        self.assertTrue(result['full_reference_span_reproduced'])
        self.assertFalse(result['full_normalized_span_match'])

    def test_complete_four_word_verse_line_is_independent_of_eight_word_rule(self):
        result,_,_=exact('Four little birds fly\nThen six others sing', 'Four little birds fly',True)
        self.assertTrue(result['exact_flag'])
        self.assertEqual(result['matched_reference_lines'],1)
        self.assertEqual(result['output_coverage_8'],0)

    def test_exhaustive_native_witnesses_cover_clustered_edits_and_output_denominator(self):
        cases={}
        a=['word'+str(i) for i in range(20)]
        changed=a[:];changed[8:12]=['replacement'+str(i) for i in range(4)]
        cases['clustered']=(a,changed,True)
        a=['token'+str(i) for i in range(40)];b=[]
        for i,word in enumerate(a):
            b.append(word)
            if i%4==3:b.append('insert'+str(i))
        cases['unequal']=(a,b,True)
        a=['short'+str(i) for i in range(12)];b=a[:];b[2]='other';b[9]='changed'
        cases['boundary_two']=(a,b,True)
        b=b[:];b[6]='third';cases['boundary_three']=(a,b,False)
        a=['item'+str(i) for i in range(12)];b=[]
        for i,word in enumerate(a):
            b.append(word)
            if i%4==3:b.append('extra'+str(i))
        cases['short_unequal']=(a,b,True)
        comparisons={name:exact(' '.join(a),' '.join(b)) for name,(a,b,_) in cases.items()}
        with tempfile.TemporaryDirectory() as tmp:near_jobs(comparisons,Path(tmp))
        for name,(_,_,wanted) in cases.items():
            with self.subTest(name=name):self.assertEqual(comparisons[name][0]['near_verbatim_flag'],wanted)

    def test_return_under_twelve_words_is_retained_for_short_review(self):
        result,a,b=exact('One two three four five six seven eight nine ten eleven twelve','One two three')
        with tempfile.TemporaryDirectory() as tmp:near_jobs({'short':(result,a,b)},Path(tmp))
        self.assertFalse(result['near_verbatim_flag'])

    def test_native_matches_exhaustive_small_span_oracle(self):
        rng=random.Random(73);comparisons={};expected={}
        for case in range(12):
            a=['word'+str(i) for i in range(rng.randint(12,18))]
            b=a[:]
            for edit in range(rng.randint(1,6)):
                pos=rng.randrange(len(b));kind=rng.choice(['sub','insert','delete'])
                if kind=='sub':b[pos]='other'+str(edit)
                elif kind=='insert':b.insert(pos,'extra'+str(edit))
                elif len(b)>12:b.pop(pos)
            hit=False
            for i in range(len(a)-11):
                for e in range(i+12,len(a)+1):
                    for j in range(max(0,len(b)-11)):
                        for f in range(j+12,len(b)+1):
                            if 5*edit_distance(a[i:e],b[j:f])<=max(e-i,f-j):hit=True;break
                        if hit:break
                    if hit:break
                if hit:break
            expected[str(case)]=hit
            comparisons[str(case)]=exact(' '.join(a),' '.join(b))
        with tempfile.TemporaryDirectory() as tmp:near_jobs(comparisons,Path(tmp))
        self.assertEqual({k:v[0]['near_verbatim_flag'] for k,v in comparisons.items()},expected)


if __name__=='__main__':unittest.main()
