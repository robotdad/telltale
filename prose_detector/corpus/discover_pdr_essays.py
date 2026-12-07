"""Small HTML-only discovery manifest; no articles are approved as human labels."""
import hashlib
import html
import json
import re
import time
import urllib.request
from prose_detector.common.storage import ROOT, check

def clean(value):
    return ' '.join(html.unescape(re.sub('<[^>]+>', '', value)).split())

def main():
    check(5*1024**2, 'corpus')
    out = ROOT/'corpus/pdr-discovery'
    out.mkdir(exist_ok=True)
    rows = {}
    for page in range(8,16):
        url = f'https://publicdomainreview.org/essays/{page}/'
        target = out/f'listing-{page}.html'
        if not target.exists():
            with urllib.request.urlopen(url, timeout=45) as response:
                raw = response.read(1024**2)
            target.write_bytes(raw)
            time.sleep(1)
        raw = target.read_bytes()
        markup = raw.decode('utf-8')
        for block in markup.split('<div class="essay-grid__cell">')[1:]:
            link = re.search(r'href="(/essay/[^\"]+)"', block)
            title = re.search(r'<p class="title">(.*?)</p>', block, re.S)
            authors = re.search(r'<p class="byline">(.*?)</p>', block, re.S)
            date = re.search(r'<div class="dateline">(.*?)</div>', block, re.S)
            if not all((link,title,authors,date)):
                continue
            date_text = clean(date.group(1))
            if not re.search(r'20(?:1[0-8])$',date_text):
                continue
            article_url = 'https://publicdomainreview.org' + html.unescape(link.group(1))
            rows[article_url] = {'url':article_url,'title':clean(title.group(1)),
                'authors':[clean(m) for m in re.findall(r'<a[^>]*>(.*?)</a>',authors.group(1),re.S)],
                'date_from_listing':date_text,'listing_url':url,
                'listing_sha256':hashlib.sha256(raw).hexdigest(),
                'license_status':'Per-essay verification required; most, not all, essays CC BY-SA',
                'historical_snapshot_status':'Not checked; current dated page is provisional grade B, not immutable pre-LLM text',
                'label':None,'split':None}
        print(f'Page {page}: {len(rows)} pre-2019 essay candidates',flush=True)
    selected = sorted(rows.values(),key=lambda r:r['url'])
    (out/'pre-2019-essay-discovery.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in selected),encoding='utf-8')
    print(json.dumps({'candidates':len(selected),'distinct_author_strings':len({a for r in selected for a in r['authors']}),'raw_listing_bytes':sum(p.stat().st_size for p in out.glob('listing-*.html'))}),flush=True)

if __name__ == '__main__':
    main()
