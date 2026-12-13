"""Arbitrary named model/checkpoint versions, loaded through adapter factories."""
import hashlib
import importlib
import json
from pathlib import Path


def file_sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024*1024),b''):digest.update(block)
    return digest.hexdigest()


class Registry:
    def __init__(self,configuration):
        self.configuration=configuration
        if configuration.get('schema_version')!=1:raise ValueError('Unsupported registry version')
        self.models={}
        for spec in configuration['models']:
            key=spec['id']
            if not isinstance(key,str) or not key or key in self.models:raise ValueError('Duplicate or invalid model version ID')
            for field in ('backbone','revision','run','adapter'):
                if not spec.get(field):raise ValueError('Missing registry field '+field)
            if spec.get('adapter_sha256'):
                module=importlib.import_module(spec['adapter'].split(':',1)[0])
                if file_sha(module.__file__)!=spec['adapter_sha256']:raise ValueError('Adapter implementation differs from registry')
            self.models[key]=dict(spec)

    @classmethod
    def read(cls,path):return cls(json.loads(Path(path).read_text(encoding='utf-8-sig')))

    def spec(self,key):
        if key not in self.models:raise ValueError('Unknown model version: '+str(key))
        return self.models[key]

    def identity(self,key):
        spec=self.spec(key)
        return hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest()

    def create(self,key):
        spec=self.spec(key)
        module,name=spec['adapter'].split(':',1)
        return getattr(importlib.import_module(module),name)(spec)

    def public(self,key):
        spec=self.spec(key)
        return {k:spec[k] for k in ('id','backbone','revision','run','train_words','checkpoint_sha256','input_policy','output_type','cutoff',
            'release_version','display_name','default','hub_id','hub_revision','artifact_manifest_sha256',
            'weights_sha256','config_sha256','tokenizer_sha256') if k in spec}|dict(identity_sha256=self.identity(key))
