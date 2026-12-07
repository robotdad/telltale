"""Owned loopback-only llama.cpp process with bounded requests and cleanup."""
import json
import os
import subprocess
import socket
import time
from urllib.request import ProxyHandler, Request, build_opener
from prose_detector.common.storage import ROOT

class LlamaServer:
    def __init__(self, model, port=None, parallel=1, thinking=False):
        self.model = model
        self.thinking=thinking
        if port is None:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as reservation:
                reservation.bind(('127.0.0.1',0))
                port=reservation.getsockname()[1]
        self.endpoint = f'http://127.0.0.1:{port}'
        self.opener = build_opener(ProxyHandler({}))
        self.port = port
        if parallel not in {1,2,4}:raise ValueError('Supported bounded parallel slots: 1, 2, 4')
        self.parallel=parallel

    def __enter__(self):
        runtime=ROOT/'runtime/llama.cpp-b12977-cuda12.4'
        out=ROOT/'experiments/generation-runtime'
        out.mkdir(parents=True,exist_ok=True)
        self.log=(out/(str(time.time_ns())+'.log')).open('wb')
        env=dict(os.environ)
        env['PATH']=str(ROOT/'neural-environment/Lib/site-packages/torch/lib')+os.pathsep+env.get('PATH','')
        self.command=[str(runtime/'llama-server.exe'),'-m',str(self.model),'--host','127.0.0.1',
            '--port',str(self.port),'-ngl','99','-c',str((8192 if self.thinking else 4096)*self.parallel),'--parallel',str(self.parallel),'--jinja',
            '--chat-template-kwargs',json.dumps({'enable_thinking':self.thinking}),'--reasoning','on' if self.thinking else 'off']
        if self.thinking:self.command+=['--reasoning-format','deepseek','--reasoning-budget','-1']
        self.process=subprocess.Popen(self.command,stdout=self.log,stderr=subprocess.STDOUT,env=env,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            for _ in range(180):
                if self.process.poll() is not None:
                    raise RuntimeError('Owned server exited; inspect generation-runtime log')
                try:
                    with self.opener.open(self.endpoint+'/health',timeout=1) as response:
                        if response.status==200:
                            return self
                except OSError:
                    time.sleep(1)
            raise TimeoutError('Model server startup timed out')
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def generate(self, prompt, seed, max_tokens=450, temperature=1.0, json_output=False, json_schema=None):
        body={'messages':[{'role':'user','content':prompt}], 'max_tokens':max_tokens,
            'temperature':temperature,'top_p':.95,'seed':seed,'stream':False,
            'chat_template_kwargs':{'enable_thinking':self.thinking}}
        if json_output:
            body['response_format']={'type':'json_object'}
        if json_schema is not None:
            body['response_format']={'type':'json_schema','json_schema':{'name':'result','strict':True,'schema':json_schema}}
        request=Request(self.endpoint+'/v1/chat/completions',json.dumps(body).encode(),{'Content-Type':'application/json'})
        start=time.perf_counter()
        with build_opener(ProxyHandler({})).open(request,timeout=600) as response:
            result=json.load(response)
        if os.path.normcase(os.path.normpath(result.get('model',''))) != os.path.normcase(os.path.normpath(str(self.model))):
            raise ValueError('Response model does not match the owned requested model')
        message=result['choices'][0]['message']
        if message.get('reasoning_content') and not self.thinking:
            raise ValueError('Unexpected reasoning output in nonthinking study configuration')
        return {'text':message['content'],'seed':seed,'temperature':temperature,'top_p':.95,'runtime_parallel_slots':self.parallel,
            'max_tokens':max_tokens,'finish':result['choices'][0]['finish_reason'],
            'usage':result.get('usage'),'timings':result.get('timings'),
            'wall_seconds':time.perf_counter()-start,'raw_response':result}

    def __exit__(self,*args):
        if self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill();self.process.wait()
        self.log.close()

if __name__=='__main__':
    model=ROOT/'models/granite-4.2-3b-gguf/granite-4.2-3b-Q4_K_M.gguf'
    with LlamaServer(model) as server:
        result=server.generate('Write a single 180-word fictional scene: a lighthouse keeper finds a sealed letter while repairing a window during a storm. Use close third-person narration. Output only the scene.',42)
    out=ROOT/'experiments/generation-runtime/granite-check.json'
    out.write_text(json.dumps({'purpose':'Runtime and generation timing only; no detector or literary-quality conclusion',
        'model_revision':'c40945d71cd90f249a56985e8155551a9188dc30','quantization':'Q4_K_M',
        'result':result},indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in {'text','raw_response'}},indent=2))
