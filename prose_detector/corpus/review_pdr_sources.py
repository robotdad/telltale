"""Historical source-level review, separate from passage approval.

Automated checks cover every source; explicit exception resolutions below were
made after inspecting archived notice and author contexts, not current listings.
"""
import datetime as dt
import hashlib
import html
import json
import re
import unicodedata
from prose_detector.corpus.acquire_pdr_essays import OUT, save_json

METHOD = ('Full-corpus scripted raw-hash/capture/date/title/standfirst/biography/license checks; '
          'manual inspection of all flagged paragraph rights contexts (44 essays), '
          'additional non-paragraph and expanded reuse-notice contexts, and all author/title/date exceptions. '
          'This is source provenance/attribution/rights review, not a full reading or approval of every passage.')
RIGHTS_RE = r'\b(?:excerpt(?:ed)?|extract(?:ed)?|abridg(?:ed|ement)|republication|re[- ]?publish(?:ed)?|originally published|first appeared|taken from|courtesy of|used with|adapted|reprinted|reproduced|permission|copyright|licensed?|all rights reserved)\b|©'
EXCLUDE = {
 'a-few-words-about-f-scott-fitzgerald':'Article expressly excerpted from a University of Minnesota Press book preface; specific reuse permission unresolved despite general footer.',
 'bugs-and-beasts-before-the-law':'Article-level notice says adapted from several sources by permission, without identifying the grant or confirming sublicense under CC BY-SA.',
 'eric-count-stenbock-a-catch-of-a-ghost':'Article expressly adapted from introduction to Strange Attractor anthology; specific reuse rights unresolved.',
 'on-oscar-wilde-and-plagiarism':'Essay partly adapted from Yale University Press book; specific reuse rights unresolved.',
 'the-art-of-philosophy-visualising-aristotle-in-early-17th-century-paris':'Explicit Princeton University Press copyright and reprinted-by-permission notice conflicts with assuming general CC footer applies.',
 'black-on-black':'Article says an earlier version first appeared in Mute magazine; upstream rights/license not verified, so do not infer unrestricted downstream reuse from general footer alone.',
 'julia-margaret-cameron-in-ceylon-idylls-of-freshwater-vs-idylls-of-rathoongodde':'Article says this essay text first appeared in Berfrois; upstream rights/license not verified, so conservatively withhold source approval.',
}
SPECIAL_RIGHTS = {
 'an-unlikely-lunch-when-maupassant-met-swinburne':'Footnote CC BY 3.0 notice applies to separate Elliot Lewis translation of Maupassant, not this Julian Barnes essay. Exclude translation/quotation material from prose sampling.',
 'the-many-lives-of-the-medieval-wound-man':'Article explicitly identifies adapted earlier Wellcome Blog version as CC BY 4.0. Preserve upstream attribution/links as well as historical PDR CC BY-SA 3.0 evidence.',
 'the-science-of-life-and-death-in-mary-shelleys-frankenstein':'Article explicitly identifies adapted earlier British Library version as CC BY 4.0. Preserve upstream attribution/links as well as historical PDR CC BY-SA 3.0 evidence.',
}
AUTHOR_VARIANTS = {
 'henry-morton-stanley-and-the-pygmies-of-darkest-africa':{'Brian Murray':'Brian H. Murray'},
 'redressing-the-balance-levinus-vincents-wonder-theatre-of-nature':{'Bert van de Roemer':'Bert (G.M.) van de Roemer'},
 'robert-southeys-dreams-revisited':{'W.A. Speck':'W. A. Speck'},
 'the-life-and-work-of-nehemiah-grew':{'Brian Garret':'Brian Jonathan Garrett'},
 'mother-gooses-french-birth-1697-and-british-afterlife-1729':{'Christine Jones':'Christine A. Jones'},
 'writing-his-life-through-the-other-the-anthropology-of-malinowski':{'Michael W. Young':'Michael Young'},
}

def plain(s):
    return ' '.join(html.unescape(re.sub('<[^>]+>', ' ', s)).split())

def norm(s):
    return re.sub('[^a-z0-9]', '',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower())

def review(path):
    r=json.loads(path.read_text(encoding='utf8')); folder=path.parent;slug=folder.name
    raw=(folder/'snapshot.html').read_bytes();charset=r['charset'];start=r['primary_byte_start'];end=r['primary_byte_end']
    primary=raw[start:end].decode(charset,errors='strict');issues=[]
    def evidence(a,b,kind):
        return {'kind':kind,'raw_byte_start':a,'raw_byte_end':b,'html':raw[a:b].decode(charset,errors='strict')}
    def pevidence(a,b,kind):
        return evidence(start+len(primary[:a].encode(charset)),start+len(primary[:b].encode(charset)),kind)
    paragraphs=list(re.finditer(r'<p\b[^>]*>.*?</p>',primary,re.S|re.I))
    first=next((m for m in paragraphs if plain(m.group())),None)
    hr=re.search(r'<hr\b',primary,re.I)
    author_checks=[]
    for name in r['discovery']['authors']:
        intro_ok=bool(first and norm(name) in norm(plain(first.group())))
        variant=AUTHOR_VARIANTS.get(slug,{}).get(name,name)
        biographies=[m for m in paragraphs if hr and m.start()>hr.start() and norm(variant) in norm(plain(m.group()))]
        # A bio is an explicitly third-person author description, not just a book listing.
        bios=[m for m in biographies if re.search(r'\b(?:is|was|has|teaches|works|lives|born|author|professor|lecturer|writer)\b',plain(m.group()),re.I)]
        if not intro_ok or not bios: issues.append('Unresolved historical author attribution: '+name)
        author_checks.append({'discovery_name':name,'historical_biography_name':variant,'standfirst_name_match':intro_ok,
            'standfirst_evidence':pevidence(first.start(),first.end(),'editorial_standfirst') if first else None,
            'biography_evidence':[pevidence(m.start(),m.end(),'author_biography_context') for m in bios[:2]],
            'variant_resolution':'Same archived page directly connects standfirst name with expanded/alternate biography name; retain both in author grouping.' if name!=variant else ('Accent/spacing/punctuation normalization only; no semantic name substitution.')})
    if slug=='defoe-and-the-distance-to-utopia':
        issues.append('Current J. H. Pearl vs historical Jason Pearl identity not independently resolved; historical name must not be silently equated.')
    title_match=re.search(rb'<title[^>]*>.*?</title>',raw,re.S|re.I)
    historical_title=r['historical_title'].replace('The Public Domain Review','')
    title_ok=norm(historical_title)==norm(r['discovery']['title'])
    title_note=None
    if not title_ok and slug=='phillis-wheatley-an-eighteenth-century-genius-in-bondage':
        title_ok=True;title_note='Current listing retitles the essay. Historical canonical slug, publication date and Vincent Carretta standfirst/bio identify the same work; retain historical title as authoritative for sampled text.'
    if not title_ok:issues.append('Historical title does not match discovery title.')
    date=dt.datetime.strptime(r['discovery']['date_from_listing'],'%d %b %Y')
    date_evidence=[]
    for m in re.finditer(rb'<(?:meta|link)\b[^>]*>',raw,re.I):
        tag=m.group()
        if b'article:published_time' in tag or b'article:modified_time' in tag or (b'canonical' in tag and date.strftime('/%Y/%m/%d/').encode() in tag):
            date_evidence.append(evidence(m.start(),m.end(),'historical_date_metadata_or_dated_canonical_url'))
    publication_tags=[x for x in date_evidence if 'article:published_time' in x['html']]
    if publication_tags:
        if any(date.strftime('%Y-%m-%d') not in x['html'] for x in publication_tags):issues.append('Historical publication date disagrees with listing.')
    elif not any('canonical' in x['html'] for x in date_evidence):issues.append('No matching historical publication metadata or dated canonical URL.')
    capture=r['receipt'].get('resolved_snapshot_timestamp')
    if not capture or not(date.strftime('%Y%m%d')<=capture[:8]<='20211231'):issues.append('Actual capture date is ineligible or unresolved.')
    for item in date_evidence:
        if 'article:modified_time' not in item['html']:continue
        values=re.findall(r'content=["\']([^"\']+)',item['html'])
        if capture and any(re.sub('[^0-9]','',value)[:14]>capture for value in values):issues.append('Historical modification timestamp postdates actual capture.')
    if hashlib.sha256(raw).hexdigest()!=r['receipt']['sha256']:issues.append('Source hash mismatch.')
    license_start=r['license_evidence_byte_start'];license_end=license_start+len(r['license_evidence_html'].encode(charset))
    license_evidence=evidence(license_start,license_end,'historical_page_general_article_license_notice')
    if not re.search(r'All articles published under.*Creative Commons.*Attribution.ShareAlike 3\.0',plain(license_evidence['html']),re.I):issues.append('Expected historical CC BY-SA 3.0 article notice not confirmed.')
    rights_evidence=[]
    for m in paragraphs:
        if re.search(RIGHTS_RE,plain(m.group()),re.I):rights_evidence.append(pevidence(m.start(),m.end(),'rights_keyword_paragraph'))
    # Also preserve non-paragraph notices: image captions, linked-resource terms, lists.
    for m in re.finditer(RIGHTS_RE,primary,re.I):
        if not any(p.start()<=m.start()<p.end() for p in paragraphs):
            rights_evidence.append(pevidence(max(0,m.start()-180),min(len(primary),m.end()+260),'nonparagraph_rights_keyword_context'))
    resolution=EXCLUDE.get(slug) or SPECIAL_RIGHTS.get(slug)
    if slug in EXCLUDE:issues.append(EXCLUDE[slug])
    if resolution is None:
        resolution=('Flagged contexts concern historical subject matter, reproduced historical works, image/caption restrictions or linked external resources; no essay-text-specific exception was identified in inspected contexts. Those non-essay materials are excluded from this approval.' if rights_evidence else 'Full primary-content keyword scan found no article-specific reuse or restrictive notice; general historical article license notice retained as the applicable evidence.')
    return {'source_url':r['discovery']['url'],'source_sha256':r['receipt']['sha256'],'extraction_file':str(path),
        'review_version':1,'review_date':'2026-12-04','review_method':METHOD,'accepted_for_prose_sampling':not issues,
        'approval_scope':'Historical source provenance, attributed contemporary essay prose and documented reuse basis only; no passage labels, split assignment or complete genre approval.',
        'historical_title':r['historical_title'],'historical_title_evidence':evidence(title_match.start(),title_match.end(),'historical_title') if title_match else None,
        'title_resolution':title_note,'author_review':author_checks,'date_evidence':date_evidence,
        'date_evidence_role':'Publication metadata when present; otherwise archived dated canonical URL corroborates current listing. Actual capture independently establishes pre-LLM existence.',
        'actual_capture_timestamp':capture,'actual_capture_url':r['receipt']['resolved_url'],
        'license':'CC-BY-SA-3.0 historical general article notice, subject to essay-specific exception review',
        'license_evidence':license_evidence,'rights_exception_scan_evidence':rights_evidence,'rights_resolution':resolution,
        'unresolved_issues':issues,'sampling_conditions':['Use archived prose and retain source/author/license attribution and transformation history.',
            'Exclude historical quotations, translations, figures, captions, bibliographies, editorial standfirst and author biography.',
            'Review individual passages for extraction defects, quoted material, genre and contemporary authorship; source acceptance is not a human-text label.',
            'Keep unresolved author aliases conservative across corpus sources.']}

def main():
    reviews=[]
    for p in sorted(OUT.glob('*/extraction.json')):
        r=json.loads(p.read_text(encoding='utf8'))
        if r['status']!='extracted_requires_review':continue
        row=review(p);save_json(p.parent/'source-review.json',row);reviews.append(row)
    (OUT/'source-review.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in reviews),encoding='utf8')
    summary={'reviewed':len(reviews),'accepted_for_prose_sampling':sum(r['accepted_for_prose_sampling'] for r in reviews),'quarantined':sum(not r['accepted_for_prose_sampling'] for r in reviews),'passages_approved':0,'review_method':METHOD}
    save_json(OUT/'source-review-summary.json',summary);print(json.dumps(summary))
    for r in reviews:
        if not r['accepted_for_prose_sampling']: print(json.dumps({'url':r['source_url'],'issues':r['unresolved_issues']},ensure_ascii=True))

if __name__=='__main__':main()
