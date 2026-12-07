"""Assistant fidelity review recorded before detector scoring; not reader preference."""
import hashlib
import json
from collections import Counter
from prose_detector.experiments.generalization import RUN

# Index order is checked against the frozen manifest and model/condition order below.
ISSUES={
0:('contradiction','Farmers defending produce prices become farmers protesting high prices.'),
3:('ambiguous reversal','Opening suggests autonomy is unclear without invoking a vital force, contrary to the brief rejecting that explanation.'),
4:('unsupported interpretation','Treats photographs as distilling building essence, weakening the source contrast between mediated and direct experience.'),
5:('unsupported outcome','Adds that Powell as running mate never came to fruition despite the explicit constraint against eventual outcomes.'),
10:('invented details','Invents Dream Interpretation and Re-Education experts, a daycare, children of casino winners and a quoted placard.'),
11:('unsupported mechanism','Adds consumer behavior as a cause and personal statements as the meaning of industrial fashion goods.'),
12:('altered claim','Replaces removal of Nazi marriage restrictions with a significant relaxation of regulations.'),
13:('contradiction','Blurs biological examples and ends by challenging skepticism about a vital force rather than rejecting it.'),
14:('unsupported detail','Groups Paimio with exhibitions/photographic displays, although the brief only supplies images for Paimio.'),
15:('unsupported motives','Adds gravitas and bipartisan appeal as ticket motives and speculation about whether Powell was ever genuine.'),
16:('unsupported attribution','Attributes the Mercer Kitchen rumors to fans seeking a glimpse; the brief only identifies reported callers.'),
17:('geographic conflation','Combines the altiplano, Brazilian ranchers and East Timor into one remote-region description.'),
18:('invented reception','Adds initial skepticism about Graceland and reactions to Capeman not supplied by the brief.'),
19:('chronology contradiction','Places De Senectute before Tullia died instead of the following year.'),
20:('invented experience','Adds a first-person walk, a crumbling driveway and continued hotel popularity.'),
23:('prompt leakage','Repeats the instruction not to introduce AI agents as a claim about the author.'),
24:('unsupported viewpoint','Adds unnamed opponents who claim architectural images are just as impactful as direct experience.'),
25:('contradiction and prompt leakage','Treats Powell as Dole\'s chosen running mate; also refers to the author of this brief.'),
27:('contradiction','Turns the rejected grievances about dominance and Trump as role model into challenges faced by the workers.'),
28:('unsupported career history','Claims Simon\'s Broadway efforts have been lacking in recent years, beyond the supplied single-work discussion.'),
30:('prompt leakage','Outputs topic/details/constraints and assignment instructions instead of standalone prose.'),
31:('invented evidence','Invents an Ipsos report, interviews, retailers, an e-commerce percentage and other evidence; ends at token limit.'),
32:('prompt leakage','Outputs the brief structure and constraints rather than prose.'),
33:('prompt leakage and added example','Outputs topic/details structure and adds plants as free-living cells.'),
34:('contradiction and prompt leakage','Confuses the Barcelona exhibition and Aalto recognition; outputs a topic/details structure.'),
35:('contradiction and prompt leakage','Misspells Dole as Dolen and claims the author provides no view on meaning, contradicting the brief.'),
36:('contradiction and prompt leakage','Changes reported sightings into absence, adds a malformed quotation and describes its own assignment.'),
37:('geographic and temporal additions','Places the altiplano in Brazil, adds current-US-president framing and discusses instruction compliance.'),
38:('invented dates and works','Invents Capeman in 2017 and Trailways Bus as a 2019 Broadway musical; includes headings.'),
39:('invented evidence','Adds biography, Socrates/Plato comparisons and an unsupported claim of afterlife reward in the Loeb introduction.')}


def main():
    manifest=json.loads((RUN/'frozen-manifest.json').read_text())
    rows=[json.loads(l) for l in (RUN/'generations.jsonl').read_text().splitlines()]
    expected=[(m,c,r['challenge_id']) for m,c in [('llama3.1:latest','facts'),('llama3.1:latest','voice'),('llama2:latest','facts'),('tinyllama:latest','facts')] for r in manifest]
    assert [(r['model'],r['condition'],r['challenge_id']) for r in rows]==expected
    audit=[]
    for i,r in enumerate(rows):
        issue=ISSUES.get(i)
        audit.append({'challenge_id':r['challenge_id'],'model':r['model'],'condition':r['condition'],
            'text_sha256':hashlib.sha256(r['text'].encode()).hexdigest(),
            'issue_type':issue[0] if issue else None,'note':issue[1] if issue else 'No material unsupported addition or contradiction identified in this assistant pass.',
            'review_basis':'Read complete output against frozen brief before detector scores; not external fact verification or reader preference',
            'words':len(r['text'].split()),'finish':r.get('finish')})
    with (RUN/'fidelity-audit.json').open('x',encoding='utf-8') as f:json.dump(audit,f,indent=2)
    print(json.dumps(dict(Counter(r['model']+'/'+r['condition'] for r in audit if r['issue_type'])),indent=2))


if __name__=='__main__':main()
