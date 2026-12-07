"""Repair only HTML-proven numeric footnote references; retain reversible evidence."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from prose_detector.corpus.build_corpus_v3 import norm, sha
from prose_detector.common.storage import ROOT

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[]
        self.tags=[]
    def handle_data(self, data): self.parts.append(data)
    def handle_starttag(self, tag, attrs): self.tags.append((tag,dict(attrs)))

def render(value):
    p=Text();p.feed(value);p.close()
    return ' '.join(''.join(p.parts).split())

def repair(row):
    data=json.loads(Path(row['extraction_file']).read_text(encoding='utf8'))
    raw=Path(row['source_path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['source_sha256']
    paragraphs={p['paragraph_id']:p for p in data['paragraphs']}
    originals=[];citations=[];base=0
    for pid in row['segment_paragraph_ids']:
        p=paragraphs[pid];markup=p['html'];charset=data['charset']
        assert raw[p['raw_byte_start']:p['raw_byte_end']].decode(charset)==markup
        assert render(markup)==p['text']
        replacements=[]
        for match in re.finditer(r'<sup\b[^>]*>\s*<a\b[^>]*>\s*([0-9]+)\s*</a>\s*</sup>',markup,re.I):
            node=Text();node.feed(match.group());number=match.group(1)
            if len(node.tags)!=2 or node.tags[0][0]!='sup' or node.tags[1][0]!='a':continue
            attrs=node.tags[1][1]
            if attrs.get('href')!='#fn'+number or attrs.get('id')!='ref'+number:continue
            if ''.join(node.parts).strip()!=number:continue
            token='\ue000CITATION'+str(len(replacements))+'\ue001'
            assert token not in markup
            replacements.append((match,number,token))
        marked=markup
        for match,number,token in reversed(replacements):marked=marked[:match.start()]+token+marked[match.end():]
        marked=render(marked);restored=marked
        evidence=[]
        for match,number,token in replacements:
            start=restored.index(token)
            restored=restored[:start]+number+restored[start+len(token):]
            byte_start=p['raw_byte_start']+len(markup[:match.start()].encode(charset))
            byte_end=p['raw_byte_start']+len(markup[:match.end()].encode(charset))
            assert raw[byte_start:byte_end].decode(charset)==match.group()
            evidence.append({'segment_start':base+start,'segment_end':base+start+len(number),
                'removed_text':number,'paragraph_id':pid,'raw_byte_start':byte_start,
                'raw_byte_end':byte_end,'raw_html':match.group(),
                'raw_html_sha256':hashlib.sha256(raw[byte_start:byte_end]).hexdigest()})
        assert restored==p['text']
        originals.append(restored);citations.extend(evidence);base+=len(restored)+1
    segment=' '.join(originals);start,end=row['segment_text_offsets']
    original=segment[start:end];assert original==row['text']
    selected=[]
    for c in citations:
        if max(start,c['segment_start'])<min(end,c['segment_end']):
            assert start<=c['segment_start']<c['segment_end']<=end
            selected.append(dict(c,local_start=c['segment_start']-start,local_end=c['segment_end']-start))
    assert selected,'No HTML-proven citations in selected span'
    clean=original
    for c in reversed(selected):
        a,b=c['local_start'],c['local_end'];assert clean[a:b]==c['removed_text']
        clean=clean[:a]+clean[b:]
    # No whitespace, punctuation, wording or arbitrary numerical changes.
    rebuilt=clean
    for c in selected:rebuilt=rebuilt[:c['local_start']]+c['removed_text']+rebuilt[c['local_start']:]
    assert rebuilt==original
    return dict(row,passage_id=row['passage_id']+'-fn1',supersedes_passage_id=row['passage_id'],
        raw_extracted_text=original,raw_extracted_text_sha256=sha(original),text=clean,
        text_sha256=sha(clean),normalized_sha256=sha(norm(clean)),citation_deletions=selected,
        repair_version='html-proven-footnote-deletion-v1',
        transformation=row['transformation']+'; deleted only proven numeric HTML footnote reference nodes; original segment offsets retained',
        audit_status='pending repaired passage review')

def main():
    exp=ROOT/'experiments/substantive-v3'
    reviews={r['passage_id']:r for r in map(json.loads,(exp/'editorial-review-pdr-memoir.jsonl').read_text(encoding='utf8').splitlines())}
    rows=list(map(json.loads,(exp/'reselected-human-candidates.jsonl').read_text(encoding='utf8').splitlines()))
    out=[];failures=[]
    for row in rows:
        review=reviews.get(row['passage_id'],{})
        if row['source']!='PDR' or review.get('accepted') is not False or not review.get('reason','').startswith('Marker-only defect'):continue
        assert sha(row['text'])==review['text_sha256']
        try:out.append(repair(row))
        except (AssertionError,ValueError,KeyError) as exc:failures.append({'passage_id':row['passage_id'],'error':repr(exc)})
    path=ROOT/'corpus/pdr-historical/citation-repaired-candidates.jsonl'
    path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in out),encoding='utf8')
    report={'repaired':len(out),'deleted_nodes':sum(len(x['citation_deletions']) for x in out),'failures':failures,'scope':'Only currently selected marker-only editorial rejections; repaired passages require full-text review.'}
    path.with_suffix('.summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
