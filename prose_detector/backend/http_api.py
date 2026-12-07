"""Small loopback JSON transport over the exact same script-callable backend."""
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
from pathlib import Path
import threading
from socketserver import ThreadingMixIn
from urllib.parse import urlsplit

ASSETS=Path(__file__).with_name('web')
STATIC={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/app.css':('app.css','text/css; charset=utf-8'),
        '/telltale.svg':('telltale.svg','image/svg+xml'),'/favicon.svg':('telltale-mark.svg','image/svg+xml')}


def handler(backend,allowed_origins=()):
    origins=set(allowed_origins)
    for origin in origins:
        parsed=urlsplit(origin)
        if parsed.scheme not in ('http','https') or not parsed.netloc or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError('Allowed origins must be exact http(s) origins without paths')
    admission=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass

        def setup(self):
            super().setup();self.connection.settimeout(30)

        def valid_host(self):
            local={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}',f'[::1]:{self.server.server_port}'}
            return self.headers.get('Host') in local | {urlsplit(origin).netloc for origin in origins}

        def send(self,status,value):
            body=json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8')
            self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)

        def do_GET(self):
            if not self.valid_host():self.send(403,dict(error='invalid_host'));return
            if self.path in STATIC:
                name,content_type=STATIC[self.path];body=(ASSETS/name).read_bytes()
                self.send_response(200);self.send_header('Content-Type',content_type)
                self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store')
                self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
                self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(body)
            elif self.path=='/health':self.send(200,dict(status='ok',protocol='document-backend-v1'))
            elif self.path=='/ready':self.send(200,dict(status='busy' if admission.locked() else 'idle',configured_models=len(backend.registry.models),loaded_model_id=backend.loaded,adapter_initialized=backend.adapter is not None,model_load_verified=getattr(backend.adapter,'model',None) is not None))
            elif self.path=='/v1/models':self.send(200,dict(models=[backend.registry.public(k) for k in backend.registry.models]))
            else:self.send(404,dict(error='not_found'))

        def do_POST(self):
            if self.path!='/v1/analyze':self.send(404,dict(error='not_found'));return
            if not self.valid_host():self.send(403,dict(error='invalid_host'));return
            origin=self.headers.get('Origin')
            expected=origins | {f'http://{self.headers.get("Host")}' ,f'https://{self.headers.get("Host")}'} if not origins else origins
            if (origin and origin not in expected) or self.headers.get('Sec-Fetch-Site')=='cross-site':self.send(403,dict(error='invalid_origin'));return
            if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':self.send(415,dict(error='json_required'));return
            if self.headers.get('Transfer-Encoding'):self.send(400,dict(error='unsupported_transfer_encoding'));return
            if not admission.acquire(blocking=False):self.send(503,dict(error='detector_busy',message='Another analysis is running. Try again after it finishes.'));return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=8*1024*1024:raise ValueError('Invalid or excessive request size')
                value=json.loads(self.rfile.read(length).decode('utf-8-sig'))
                if not isinstance(value,dict):raise ValueError('Request must be a JSON object')
                result=backend.analyze(value)
            except (ValueError,KeyError,TypeError) as error:self.send(400,dict(error='invalid_request',message=str(error)))
            except Exception:self.send(500,dict(error='detector_failure',message='Inspect the server runtime; no partial verdict was returned'))
            else:self.send(200,result)
            finally:admission.release()
    return Handler


class BoundedServer(ThreadingMixIn,HTTPServer):
    daemon_threads=False
    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(8)
        super().__init__(*args,**kwargs)

    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            try:request.sendall(b'HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            finally:self.shutdown_request(request)
            return
        try:super().process_request(request,client_address)
        except BaseException:self.slots.release();raise

    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()


def serve(backend,host='127.0.0.1',port=8087,allowed_origins=()):
    import ipaddress
    if host!='localhost' and not ipaddress.ip_address(host).is_loopback:raise ValueError('This research server binds to loopback only')
    with BoundedServer((host,port),handler(backend,allowed_origins)) as server:server.serve_forever()
