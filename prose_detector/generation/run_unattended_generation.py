"""Independent, resumable six-model batch supervisor; no training.

Run from the user's normal Windows session using Start-Generation.cmd.
An OS lock prevents duplicate supervisors. All worker output goes to disk.
Uses pinned, project-local Codex CLI 0.174.0 for Sol/Terra/Luna.
"""
from prose_detector.common.paths import REPO_ROOT
import argparse
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time
from prose_detector.generation.generate_claude_corpus import FOLDER, write_json

REPO = REPO_ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume',action='store_true',help='Clear a prior deliberate STOP after acquiring the exclusive lock')
    args = parser.parse_args()
    control = FOLDER/'unattended'
    control.mkdir(exist_ok=True)
    lock = (control/'supervisor.lock').open('a+b')
    if lock.seek(0, os.SEEK_END) == 0:
        lock.write(b'0'); lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print('An unattended supervisor is already running.')
        return 2
    stop = FOLDER/'claude'/'STOP'
    if stop.exists() and args.resume:
        stop.unlink()
    if stop.exists():
        print('STOP is present. Remove it explicitly before resuming.')
        return 2
    started = time.time()
    logs = []; workers = []
    state = {'pid':os.getpid(),'started_epoch':started,'state':'starting',
        'training_started':False,'active_families':['sol','terra','luna','opus','sonnet','haiku'],
        'unavailable_families':{},
        'stop_file':str(stop)}
    write_json(control/'status.json',state)
    try:
        for provider in ('claude','codex'):
            for partition in range(3):
                log = (control/f'{provider}-partition-{partition}.log').open('ab',buffering=0)
                logs.append(log)
                command=[sys.executable,'-m',f'prose_detector.generation.generate_{provider}_corpus',
                    '--partitions','3','--partition-index',str(partition)]
                command.append('--resume-interrupted')
                proc = subprocess.Popen(command,cwd=REPO,stdout=log,stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                workers.append(proc)
        state['worker_pids'] = [p.pid for p in workers]
        while True:
            subprocess.run([sys.executable,'-m','prose_detector.generation.generation_status'],cwd=REPO,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60,check=True,
                creationflags=subprocess.CREATE_NO_WINDOW)
            progress = json.loads((FOLDER/'generation-status.json').read_text(encoding='utf-8'))
            state.update(heartbeat_epoch=time.time(),state='stopping' if stop.exists() else 'running',
                saved_valid=progress['total_saved_valid'],models=progress['models'],
                worker_exit_codes=[p.poll() for p in workers])
            if all(p.poll() is not None for p in workers):
                state['state'] = ('collection_complete' if all(progress['models'][f]['remaining']==0
                    and not progress['models'][f]['record_errors'] for f in state['active_families'])
                    else 'stopped_by_user' if stop.exists() else 'stopped_incomplete')
                write_json(control/'status.json',state)
                break
            write_json(control/'status.json',state)
            time.sleep(15)
        subprocess.run([sys.executable,'-m','prose_detector.review.build_comparison_views'],cwd=REPO,
            stdout=subprocess.DEVNULL,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        return 0 if state['state'] in ('collection_complete','stopped_by_user') else 1
    except BaseException as error:
        state.update(state='supervisor_error',error=repr(error),heartbeat_epoch=time.time())
        write_json(control/'status.json',state)
        stop.touch()
        for proc in workers:
            try: proc.wait(timeout=260)
            except subprocess.TimeoutExpired: proc.terminate()
        raise
    finally:
        for log in logs: log.close()
        lock.close()


if __name__=='__main__':
    raise SystemExit(main())
