"""Script and optional HTTP entry points for versioned detector analysis."""
import argparse
import json
from pathlib import Path
import sys

from .registry import Registry
from .service import DetectorBackend


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['models','analyze','serve'])
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--registry',type=Path,help='Experiment registry for retained checkpoints')
    source.add_argument('--model-dir',type=Path,action='append',help='Downloaded model bundle; repeat for comparison, first is default')
    p.add_argument('--cache',type=Path)
    p.add_argument('--input',type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8087)
    p.add_argument('--allowed-origin',action='append',default=[],help='Exact authorized browser origin for a reverse proxy; repeat for multiple origins')
    args=p.parse_args()
    if args.model_dir:
        if args.cache:p.error('--cache is only supported with --registry; downloaded bundles use the retained cache-free runtime')
        from .bundle import load_download,load_downloads
        settings=json.loads((args.model_dir[0]/'telltale.json').read_text(encoding='utf-8'))
        catalog=json.loads(Path(__file__).with_name('releases.json').read_text(encoding='utf-8'))
        published=settings.get('model_id') in {m['model_id'] for m in catalog['models']}
        backend=load_downloads(args.model_dir) if published or len(args.model_dir)>1 else load_download(args.model_dir[0])
    else:
        registry=Registry.read(args.registry)
        if args.cache:args.cache.parent.mkdir(parents=True,exist_ok=True)
        backend=DetectorBackend(registry,args.cache)
    try:
        if args.action=='models':
            print(json.dumps([backend.registry.public(k) for k in backend.registry.models],indent=2));return
        if args.action=='serve':
            from .http_api import serve
            serve(backend,args.host,args.port,args.allowed_origin);return
        request=json.loads(args.input.read_text(encoding='utf-8-sig') if args.input else sys.stdin.read())
        result=backend.analyze(request)
        encoded=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+'\n'
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(encoded,encoding='utf-8')
        else:print(encoded,end='')
    finally:backend.close()


if __name__=='__main__':main()
