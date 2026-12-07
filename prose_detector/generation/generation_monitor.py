"""Readable progress with stale-heartbeat detection (no generation side effects)."""
import json
import time
from prose_detector.generation.generate_claude_corpus import FOLDER

path = FOLDER/'unattended'/'status.json'
if not path.exists():
    print('Unattended generation has not started.')
else:
    status = json.loads(path.read_text(encoding='utf-8'))
    age = time.time()-status.get('heartbeat_epoch',status['started_epoch'])
    state = status['state']
    if state in ('starting','running','stopping') and age>90:
        state = 'NO RECENT HEARTBEAT - do not assume generation is running'
    print(f'Status: {state}; last update {age:.0f} seconds ago')
    for family,row in status.get('models',{}).items():
        print(f"{family:8s} {row['saved_valid']:4d}/552 saved; {row['refused']} refusals; {row['remaining']} remaining")
    print('Scripted routes: Claude Opus/Sonnet/Haiku and Codex Sol/Terra/Luna.')
    print('Training paused.')
