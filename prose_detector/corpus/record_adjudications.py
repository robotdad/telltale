"""Materialize explicit assistant decisions with exact passage text hashes."""
from prose_detector.common.paths import CONFIG_DIR
import hashlib
import json
from pathlib import Path
from prose_detector.common.storage import ROOT

def main():
 root=ROOT/'experiments/substantive-v3';rows={}
 for path in list(root.glob('human-candidates*.jsonl'))+[root/'reselected-human-candidates.jsonl']:
  for line in path.read_text(encoding='utf-8').splitlines():
   row=json.loads(line);rows[row['passage_id']]=row
 decisions=json.loads((CONFIG_DIR / 'passage_adjudications.json').read_text(encoding='utf-8'))
 previous_path=root/'passage-adjudications.jsonl'
 previous={r['passage_id']:r for r in map(json.loads,previous_path.read_text(encoding='utf-8').splitlines())} if previous_path.exists() else {}
 output=[]
 for rid,(accepted,reason,scope) in decisions.items():
  if rid not in rows:
   record=previous[rid];record.update(accepted=accepted,reason=reason,scope=scope);output.append(record);continue
  row=rows[rid]
  output.append({'passage_id':rid,'text_sha256':hashlib.sha256(row['text'].encode()).hexdigest(),
   'accepted':accepted,'reason':reason,'scope':scope,'document_id':row['document_id'],
   'source_offsets_decoded_chars':row.get('source_offsets_decoded_chars'),
   'method':'Assistant inspected the full selected passage and adjudicated the flagged issue; no detector score consulted'})
 (root/'passage-adjudications.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in output),encoding='utf-8')
 print('Recorded decisions:',len(output))

if __name__=='__main__':main()
