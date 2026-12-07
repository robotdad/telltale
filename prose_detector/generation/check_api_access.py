"""Read-only provider authentication and model checks; never submit generation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from prose_detector.common.paths import REPO_ROOT, LOCAL_DATA

ENDPOINTS={'openai':'https://api.openai.com/v1/models',
           'anthropic':'https://api.anthropic.com/v1/models'}
KEYS={'openai':'OPENAI_API_KEY','anthropic':'ANTHROPIC_API_KEY'}
SAFE_ERRORS={'invalid_api_key','authentication_error','permission_error','model_not_found',
             'not_found_error','rate_limit_error','insufficient_quota','billing_error',
             'invalid_request_error','organization_on_hold'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_provider_keys(path, *, include_user_environment=False):
    """Read only the two named entries; no dotenv evaluation or environment writes."""
    values={}
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            match=re.match(r'\s*(?:export\s+)?(OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*=\s*(.*)$',line)
            if not match:continue
            value=match[2].strip()
            if value[:1] in {'"',"'"}:
                closing=value.find(value[0],1)
                if closing<0:raise ValueError('Unterminated provider key entry')
                value=value[1:closing]
            else:value=re.split(r'\s+#',value,maxsplit=1)[0].strip()
            values[match[1]]=value
    persisted={}
    if include_user_environment and os.name=='nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as registry:
                for name in KEYS.values():
                    try:persisted[name]=winreg.QueryValueEx(registry,name)[0]
                    except OSError:pass
        except OSError:pass
    return {provider:(os.environ.get(name) or persisted.get(name) or values.get(name)) for provider,name in KEYS.items()}


def safe_error(body):
    try:
        error=json.loads(body).get('error',{})
        return {k:error[k] for k in ('type','code') if error.get(k) in SAFE_ERRORS}
    except (ValueError,TypeError,AttributeError):return {}


def get_json(url, headers):
    opener=build_opener(NoRedirect())
    try:
        with opener.open(Request(url,headers=headers,method='GET'),timeout=30) as response:
            return {'http_status':response.status,'request_id':response.headers.get('x-request-id') or response.headers.get('request-id')},json.load(response)
    except HTTPError as error:
        # Provider messages can echo key fragments. Never print or persist them.
        return {'http_status':error.code,'error':safe_error(error.read())},None
    except (URLError,TimeoutError,OSError,ValueError) as error:
        return {'http_status':None,'network_error_type':type(error).__name__},None


def openai_batch_reference(model, private_out):
    page='gpt-4o' if model.startswith('gpt-4o-') else model
    url='https://developers.openai.com/api/docs/models/'+quote(page,safe='')+'.md'
    result={'source':url,'supported':None,'evidence':'official_model_card'}
    try:
        with build_opener(NoRedirect()).open(Request(url,headers={'Accept':'text/markdown'}),timeout=30) as response:
            raw=response.read()
        content=raw.decode('utf-8')
        row=re.search(r'^\|\s*Batch\s*\|\s*`?v1/batch`?\s*\|\s*(Supported|Not supported)\s*\|',content,re.M|re.I)
        if row:result['supported']=row[1].casefold()=='supported'
        result['source_sha256']=hashlib.sha256(raw).hexdigest()
        private_out.mkdir(parents=True,exist_ok=True)
        (private_out/(page+'-model-card.md')).write_bytes(raw)
    except HTTPError as error:result['http_status']=error.code
    except (URLError,TimeoutError,OSError) as error:result['network_error_type']=type(error).__name__
    return result


def probe_provider(provider, key, selected, private_out):
    result={'provider':provider,'credential_present':bool(key),'authenticated':False,'models':[]}
    if not key:return result
    headers={'Authorization':'Bearer '+key,'Accept':'application/json'}
    if provider=='anthropic':headers['anthropic-version']='2026-10-21'
    catalog={};calls=[];after=None
    for page in range(100):
        query={'limit':1000} if provider=='anthropic' else {}
        if after:query['after_id']=after
        url=ENDPOINTS[provider]+('?' + urlencode(query) if query else '')
        receipt,body=get_json(url,headers);calls.append(receipt)
        if body is None:
            result['model_list_requests']=calls
            return result
        result['authenticated']=True
        for item in body.get('data',[]):catalog[item['id']]=item
        if not body.get('has_more'):break
        next_cursor=body.get('last_id')
        if not next_cursor or next_cursor==after:raise ValueError('Invalid model pagination')
        after=next_cursor
    else:raise ValueError('Model pagination limit exceeded')
    result['model_list_requests']=calls
    result['listed_model_count']=len(catalog)
    selected_details=[]
    for model in selected:
        detail=catalog.get(model);retrieval=None
        if detail is None:
            retrieval,detail=get_json(ENDPOINTS[provider]+'/'+quote(model,safe=''),headers)
        entry={'requested_model':model,'available':detail is not None,
               'evidence':'authenticated_model_list' if model in catalog else 'authenticated_model_retrieve',
               'resolved_model_id':detail.get('id') if detail else None}
        if retrieval:entry['retrieval']=retrieval
        if detail:
            batch=detail.get('capabilities',{}).get('batch',{}) if detail.get('capabilities') else {}
            entry['batch_supported_reported']=batch.get('supported')
            entry['lifecycle_reported']=detail.get('lifecycle')
            if provider=='openai':entry['batch_support']=openai_batch_reference(model,private_out)
            else:entry['batch_support']={'supported':batch.get('supported'),'evidence':'authenticated_model_capabilities'}
            selected_details.append(detail)
        result['models'].append(entry)
    private_out.mkdir(parents=True,exist_ok=True)
    # Response metadata only; no request headers, dotenv contents or error messages.
    (private_out/(provider+'-selected-models.json')).write_text(json.dumps(selected_details,indent=2)+'\n',encoding='utf-8')
    return result


def check(dotenv, out, private_out):
    config=json.loads((REPO_ROOT/'configs/generation_fixed_humans.json').read_text())
    models=list(config['models'].values())+list(config['retained_models'])
    keys=read_provider_keys(dotenv,include_user_environment=True)
    def probe(provider):
        selected=[model for model in models if model.startswith('claude-')==(provider=='anthropic')]
        return probe_provider(provider,keys[provider],selected,private_out)
    with ThreadPoolExecutor(max_workers=2) as pool:providers=list(pool.map(probe,ENDPOINTS))
    result={'schema_version':1,'checked_at_utc':datetime.now(timezone.utc).isoformat(),
            'check':'authenticated_GET_model_list_and_missing_exact_ID_retrieval',
            'generation_requests_submitted':0,'batches_submitted':0,
            'selected_full_models':list(config['models'].values()),'retained_only_models':list(config['retained_models']),
            'providers':providers,
            'limitation':'Model metadata access is checked; inference, batch execution and billing capacity are not tested by GET requests.'}
    checked=[m for provider in providers for m in provider['models']]
    result['all_keys_authenticated']=all(p['authenticated'] for p in providers)
    result['all_selected_models_available']=len(checked)==len(models) and all(m['available'] for m in checked)
    result['all_selected_models_batch_supported']=len(checked)==len(models) and all(m.get('batch_support',{}).get('supported') is True for m in checked)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dotenv',type=Path,default=Path.home()/'.env')
    parser.add_argument('--out',type=Path,default=REPO_ROOT/'data/generation-plan/fixed-human-1000-v1/api-access.json')
    parser.add_argument('--private-out',type=Path,default=LOCAL_DATA/'api-preflight')
    args=parser.parse_args()
    print(json.dumps(check(args.dotenv,args.out,args.private_out),indent=2))


if __name__=='__main__':main()
