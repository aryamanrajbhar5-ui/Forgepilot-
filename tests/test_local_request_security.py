import asyncio
import http.client
import json
import threading
import unittest
from unittest import mock
from websockets.datastructures import Headers
import app
import bridge

class HttpSecurityTests(unittest.TestCase):
    def setUp(self):
        self.server = app.create_http_server(port=0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def req(self, method, path, headers=None, body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse(); return r.status, r.read()
        finally:
            c.close()
    def test_same_origin_dashboard(self):
        self.assertEqual(self.req('GET','/')[0],200)
        self.assertEqual(self.req('POST','/api/skills/content', {'Origin':f'http://127.0.0.1:{self.port}','Content-Type':'application/json'}, '{}')[0],404)
    def test_foreign_origin_and_host(self):
        self.assertEqual(self.req('POST','/api/quit', {'Origin':'https://evil.invalid','Content-Type':'application/json'}, '{}')[0],403)
        self.assertEqual(self.req('GET','/', {'Host':f'evil.invalid:{self.port}'})[0],403)
    def test_invalid_body(self):
        self.assertEqual(self.req('POST','/api/quit', {'Content-Type':'text/plain'}, '{}')[0],415)
        for body in ('{broken','[]','null'):
            self.assertEqual(self.req('POST','/api/quit', {'Content-Type':'application/json'}, body)[0],400)

class SocketSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_foreign_origin_rejected_before_registration(self):
        ws=mock.Mock(); ws.request=mock.Mock(headers=Headers([('Origin','https://evil.invalid')]))
        ws.close=mock.AsyncMock()
        with mock.patch.object(bridge.EXTENSION_CONTROL,'connect_client') as register:
            await bridge.handler(ws)
            register.assert_not_called()
        ws.close.assert_awaited_once_with(code=1008,reason='Untrusted browser origin')
    async def test_extension_origin_accepted_and_nonobject_ignored(self):
        from test_bridge_extension_mode import FakeWebSocket
        ws=FakeWebSocket(['null','[]','123',json.dumps({'type':'ping','id':'ok'})])
        ws.request=mock.Mock(headers=Headers([('Origin','chrome-extension://'+'a'*32)]))
        with mock.patch.object(bridge,'probe_studio',return_value={'app':False,'place':False}), mock.patch.object(bridge,'_roblox_studio_app_running',return_value=False):
            await bridge.handler(ws)
        self.assertTrue(any(m.get('type')=='pong' and m.get('id')=='ok' for m in ws.sent))
