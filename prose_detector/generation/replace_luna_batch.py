"""User-authorized replacement of the stalled original Luna pilot; no blind replay."""
import argparse
import json
from pathlib import Path
import time

from prose_detector.generation import api_batches as batches
from prose_detector.generation.check_api_access import read_provider_keys
from prose_detector.review.generated_collection import supervisor_lock

ORIGINAL = 'batch_6b14ba5e898c81909f422e52bb18ca50'
RECEIPT = batches.REPO_ROOT/'data/generation-plan/representative-v2/luna-replacement.json'


def replacement_job(job):
    result = dict(job)
    for field in ('batch_id','provider_status','last_checked_at','submitted_at','collected_at','outcomes','error','submission_started_at'):
        result.pop(field, None)
    result.update(state='prepared', replacement_of_batch_id=job['batch_id'],
                  replacement_authorization='User instruction, 5 December 2026: drop the current Luna batch and resubmit',
                  replacement_prepared_at=batches.now())
    return result


def replace(wait_seconds=600):
    with supervisor_lock():
        folder=batches.ROOT/'pilot-12/luna'
        path=folder/'job.json'
        job=json.loads(path.read_text(encoding='utf-8'))
        if job.get('batch_id') != ORIGINAL:
            # Accepted or ambiguous replacement is never repeated.
            if job.get('replacement_of_batch_id') == ORIGINAL:
                return {'status':'replacement_already_recorded','job':batches.public_job(job)}
            raise ValueError('Active Luna batch is not the specifically authorized original')
        if job['state']=='collected':
            return {'status':'original_already_collected_no_duplicate_submission'}
        if not (folder/'requests.jsonl').is_file() or batches.sha((folder/'payload.json').read_bytes()) != job['payload_sha256']:
            raise ValueError('Original frozen request snapshot is missing or changed; no cancellation sent')
        keys=read_provider_keys(batches.REPO_ROOT/'.env',include_user_environment=True)
        archive=folder/'attempts'/ORIGINAL
        archive.mkdir(parents=True,exist_ok=True)
        for name in ('job.json','payload.json','requests.jsonl','submission-response.json','latest-status.json'):
            source=folder/name
            if source.exists() and not (archive/name).exists():
                (archive/name).write_bytes(source.read_bytes())
        status=json.loads(batches.http('openai','GET','/v1/batches/'+ORIGINAL,keys['openai']))
        receipt={'old_batch_id':ORIGINAL,'checked_at':batches.now(),'status':'cancellation_pending',
                 'requested_model':job['model'],'assignments':job['count'],'payload_sha256':job['payload_sha256'],
                 'old_provider_status':status['status'],'old_request_counts':status['request_counts'],
                 'old_attempt_archive':'private://generation/representative-v2/pilot-12/luna/attempts/'+ORIGINAL,
                 'partial_old_outputs_policy':'Preserve privately outside active primary results; replacement is the active attempt',
                 'new_generation_scope':'Same twelve frozen pilot prompts, same model/settings; no new briefs'}
        batches.save(RECEIPT,receipt)
        if status['status']=='completed':
            batches.poll_one(path,keys)
            receipt.update(status='original_completed_before_cancellation_no_duplicate_submission')
            batches.save(RECEIPT,receipt)
            return receipt
        if status['status'] not in ('cancelling','cancelled','failed','expired'):
            status=json.loads(batches.http('openai','POST','/v1/batches/'+ORIGINAL+'/cancel',keys['openai']))
            batches.save(archive/'cancel-response.json',status)
        receipt.update(old_provider_status=status['status'],checked_at=batches.now())
        batches.save(RECEIPT,receipt)
        deadline=time.monotonic()+wait_seconds
        while status['status'] not in ('cancelled','failed','expired'):
            if time.monotonic()>=deadline:
                receipt.update(old_provider_status=status['status'],checked_at=batches.now())
                batches.save(RECEIPT,receipt)
                return receipt
            time.sleep(10)
            status=json.loads(batches.http('openai','GET','/v1/batches/'+ORIGINAL,keys['openai']))
            if status['status']=='completed':
                batches.poll_one(path,keys)
                receipt.update(status='original_completed_during_cancellation_no_duplicate_submission')
                batches.save(RECEIPT,receipt)
                return receipt
        batches.save(archive/'terminal-response.json',status)
        for field in ('output_file_id','error_file_id'):
            if status.get(field):
                raw=batches.http('openai','GET','/v1/files/'+status[field]+'/content',keys['openai'])
                (archive/(field+'.jsonl')).write_bytes(raw)
        receipt.update(status='old_terminal_replacement_prepared',old_provider_status=status['status'],
                       old_request_counts=status['request_counts'],old_terminal_at=batches.now())
        batches.save(RECEIPT,receipt)
        batches.save(path,replacement_job(job))
        replacement=batches.submit_one(path,keys)
        receipt.update(status='replacement_'+replacement['state'],new_batch_id=replacement.get('batch_id'),
                       new_provider_status=replacement.get('provider_status'),checked_at=batches.now())
        batches.save(RECEIPT,receipt)
        batches.run('poll','pilot-12')
        return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait-seconds',type=int,default=600)
    args=parser.parse_args()
    print(json.dumps(replace(args.wait_seconds),indent=2),flush=True)


if __name__=='__main__': main()
