"""Restrict a child job to approved package/data hosts through the existing proxy.

This does not replace or bypass the execution environment's upstream proxy.
Unknown hosts are rejected locally before any upstream connection is opened.
"""
import http.server
import os
import select
import socket
import subprocess
import sys
import threading
from urllib.parse import urlsplit

HOSTS={'pypi.org','files.pythonhosted.org','download.pytorch.org','download-r2.pytorch.org',
       'huggingface.co','cdn-lfs.huggingface.co','cdn-lfs-us-1.huggingface.co',
       'cas-bridge.xethub.hf.co','cas-server.xethub.hf.co','us.aws.cdn.hf.co',
       'llds.ling-phil.ox.ac.uk','ota.bodleian.ox.ac.uk','www.ota.ox.ac.uk',
       'www.natcorp.ox.ac.uk','www.gutenberg.org', 'archive.org',
       'craphound.com'}


def main():
    upstream=urlsplit(os.environ.get('HTTPS_PROXY',''))
    if upstream.scheme!='http' or upstream.hostname not in {'127.0.0.1','localhost'} or upstream.username:
        raise RuntimeError('Expected existing local execution proxy without URL credentials')
    blocked=set()
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_CONNECT(self):
            host,sep,port=self.path.rpartition(':')
            # IA serves selected corpus derivatives through its own storage
            # subdomains. Other destinations, including telemetry, stay blocked.
            allowed = host.casefold() in HOSTS or host.casefold().endswith('.archive.org')
            if not allowed or port!='443':
                blocked.add(host);self.send_error(403,'Destination not in task allowlist');return
            try:
                with socket.create_connection((upstream.hostname,upstream.port),timeout=60) as remote:
                    remote.sendall(f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode())
                    header=b''
                    while b'\r\n\r\n' not in header and len(header)<65536:
                        chunk=remote.recv(1)
                        if not chunk:raise ConnectionError('Upstream closed')
                        header+=chunk
                    self.connection.sendall(header)
                    if b' 200 ' not in header.split(b'\r\n',1)[0]:return
                    self.connection.settimeout(None);remote.settimeout(None)
                    while True:
                        ready,_,_=select.select([self.connection,remote],[],[],120)
                        if not ready:return
                        for src in ready:
                            data=src.recv(65536)
                            if not data:return
                            (remote if src is self.connection else self.connection).sendall(data)
            except (OSError,ConnectionError):return
        def do_GET(self):self.send_error(403,'Only HTTPS CONNECT is enabled')
        def do_POST(self):self.send_error(403,'Only HTTPS CONNECT is enabled')
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.daemon_threads=True
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    env=dict(os.environ);proxy=f'http://127.0.0.1:{server.server_port}'
    for key in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'):env[key]=proxy
    for key in ('NO_PROXY','no_proxy'):env[key]='127.0.0.1,localhost,::1'
    for key in ('DO_NOT_TRACK','HF_HUB_DISABLE_TELEMETRY','DOTNET_CLI_TELEMETRY_OPTOUT','VSCMD_SKIP_SENDTELEMETRY','POWERSHELL_TELEMETRY_OPTOUT'):env[key]='1'
    env['OTEL_SDK_DISABLED']='true';env['RUST_LOG']='error'
    try: result=subprocess.run(sys.argv[1:],env=env,check=False)
    finally:server.shutdown();server.server_close()
    print('Restricted network destinations blocked:',sorted(blocked),flush=True)
    raise SystemExit(result.returncode)


if __name__=='__main__':main()
