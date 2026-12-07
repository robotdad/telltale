import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from prose_detector.backend.http_api import handler, BoundedServer
from prose_detector.backend.service import DetectorBackend
from tests.test_backend import Adapter, registry


class FrontendTests(unittest.TestCase):
    def setUp(self):
        self.backend=DetectorBackend(registry())
        self.server=BoundedServer(('127.0.0.1',0),handler(self.backend))
        self.url=f'http://127.0.0.1:{self.server.server_port}'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()

    def tearDown(self):
        self.server.shutdown();self.thread.join();self.server.server_close();self.backend.close()

    def test_assets_are_same_origin_and_no_path_traversal(self):
        for path,content_type in [('/','text/html'),('/app.js','text/javascript'),('/app.css','text/css'),('/telltale.svg','image/svg+xml'),('/favicon.svg','image/svg+xml')]:
            with urlopen(self.url+path) as response:
                self.assertIn(content_type,response.headers['Content-Type'])
                self.assertIn("default-src 'self'",response.headers['Content-Security-Policy'])
                self.assertEqual(response.headers['Cache-Control'],'no-store')
        with self.assertRaises(HTTPError) as ctx:urlopen(self.url+'/../registry.json')
        self.assertEqual(ctx.exception.code,404)
        with urlopen(self.url+'/ready') as response:
            state=json.load(response);self.assertEqual(state['status'],'idle');self.assertFalse(state['model_load_verified'])

    def test_browser_origin_host_and_content_type_checked_before_inference(self):
        for headers,expected in [({'Content-Type':'application/json','Origin':'https://evil.example'},403),({'Content-Type':'text/plain'},415),({'Content-Type':'application/json','Host':'evil.example'},403)]:
            with patch.object(self.backend,'analyze') as analyze:
                with self.assertRaises(HTTPError) as ctx:urlopen(Request(self.url+'/v1/analyze',data=b'{}',headers=headers))
                self.assertEqual(ctx.exception.code,expected);analyze.assert_not_called()

    def test_busy_admission_rejects_second_analysis_but_liveness_works(self):
        started=threading.Event();release=threading.Event();outcome=[]
        def slow(request):started.set();release.wait(3);return {'test_only':True}
        def submit():
            with urlopen(Request(self.url+'/v1/analyze',data=b'{}',headers={'Content-Type':'application/json'})) as response:outcome.append(json.load(response))
        with patch.object(self.backend,'analyze',side_effect=slow):
            worker=threading.Thread(target=submit);worker.start()
            try:
                self.assertTrue(started.wait(2))
                with urlopen(self.url+'/health') as response:self.assertEqual(json.load(response)['status'],'ok')
                with urlopen(self.url+'/ready') as response:self.assertEqual(json.load(response)['status'],'busy')
                with self.assertRaises(HTTPError) as ctx:urlopen(Request(self.url+'/v1/analyze',data=b'{}',headers={'Content-Type':'application/json'}))
                self.assertEqual(ctx.exception.code,503)
            finally:release.set();worker.join()
        self.assertEqual(outcome,[{'test_only':True}])

    def test_exact_proxy_origin_accepts_configured_host_and_rejects_others(self):
        origin='https://private.example:9443'
        server=BoundedServer(('127.0.0.1',0),handler(self.backend,[origin]))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}/v1/analyze'
            with patch.object(self.backend,'analyze',return_value={'test_only':True}):
                with urlopen(Request(url,data=b'{}',headers={'Content-Type':'application/json','Host':'private.example:9443','Origin':origin})) as response:
                    self.assertEqual(json.load(response),{'test_only':True})
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(Request(url,data=b'{}',headers={'Content-Type':'application/json','Host':'private.example:9443','Origin':'https://private.example:9444'}))
                self.assertEqual(ctx.exception.code,403)
        finally:server.shutdown();thread.join();server.server_close()

    def test_requested_evidence_cutoff_does_not_mutate_registry_or_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            r=registry();adapter=Adapter(.8)
            with patch.object(r,'create',return_value=adapter):
                backend=DetectorBackend(r,Path(folder)/'cache.sqlite')
                request=dict(text=' '.join(['word']*200),model_ids=['a-v1'])
                self.assertTrue(backend.analyze(request)['results']['a-v1']['flagged'])
                self.assertFalse(backend.analyze(request|dict(evidence_cutoffs={'a-v1':.9}))['results']['a-v1']['flagged'])
                self.assertTrue(backend.analyze(request)['results']['a-v1']['flagged'])
                self.assertEqual(adapter.calls,1);self.assertNotIn('cutoff',r.spec('a-v1'));backend.close()
        for cutoffs in [{'missing':.8},{'a-v1':True},{'a-v1':float('nan')},{'a-v1':-1}]:
            with patch.object(self.backend,'predict') as predict:
                with self.assertRaises(ValueError):self.backend.analyze(request|dict(evidence_cutoffs=cutoffs))
                predict.assert_not_called()


if __name__=='__main__':unittest.main()
