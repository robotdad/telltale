"""Dedicated regular-API switch for a single accepted mixed batch; no blind replay."""
import argparse
from pathlib import Path
import time

from prose_detector.generation import mixed_text as mixed,mixed_collection as collection
from prose_detector.generation.check_api_access import read_provider_keys


def run(folder,key):
    path=folder/key/'job.json'
    keys=read_provider_keys(Path.home()/'.env',include_user_environment=True)
    with mixed.owner(path.parent/'direct-worker'):
        mixed.verify(folder)
        job=collection.load(path)
        if job['state']=='collected':return
        if job['state'] not in ('direct_background_pending','direct_background_running'):
            raise ValueError('Dedicated direct route must be reserved first')
        provider=job['provider']
        endpoint=('/v1/batches/' if provider=='openai' else '/v1/messages/batches/')+job['batch_id']
        if not (path.parent/'direct-cancel-response.json').exists():
            status=collection.json.loads(mixed.api.http(provider,'GET',endpoint,keys[provider]))
            terminal=status.get('status') in ('cancelled','completed','expired','failed') if provider=='openai' else status.get('processing_status')=='ended'
            if not terminal:
                response=collection.json.loads(mixed.api.http(provider,'POST',endpoint+'/cancel',keys[provider]))
                mixed.save(path.parent/'direct-cancel-response.json',response)
            else:mixed.save(path.parent/'direct-cancel-response.json',status)
        while not mixed.recover_cancelled(path,keys,ready_state='direct_background_pending'):
            job=collection.load(path);job['state']='direct_background_pending';mixed.save(path,job)
            time.sleep(15)
        job=collection.load(path);job.update(state='direct_background_running',route='batch_then_direct',direct_started_at=mixed.api.now())
        mixed.save(path,job)
        mixed.direct(path,keys)
        mixed.save(collection.PUBLIC/(key+'-regular-completion.json'),mixed.api.public_job(collection.load(path)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True);parser.add_argument('--model',required=True)
    args=parser.parse_args()
    if any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in args.run+args.model):
        raise ValueError('Unsafe run or model key')
    folder=mixed.ROOT/args.run;path=folder/args.model/'job.json'
    try:run(folder,args.model)
    except Exception as error:
        job=collection.load(path);job.update(state='direct_background_failed',error=str(error));mixed.save(path,job)
        mixed.save(collection.PUBLIC/(args.model+'-regular-error.json'),dict(at=mixed.api.now(),error=str(error),
            instruction='Reconcile saved direct responses and started markers before resuming; never blindly resubmit'))
        raise


if __name__=='__main__':main()
