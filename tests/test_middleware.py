import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import TestCase

from scrapy import Request
from scrapy.exceptions import IgnoreRequest
from scrapy.utils.reactor import install_reactor

install_reactor("twisted.internet.asyncioreactor.AsyncioSelectorReactor")

from twisted.internet import reactor
from scrapy_prefetch import PrefetchMiddleware


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.call = (
            self.path, self.headers["X-API-Key"],
            json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
        )
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({
            "data": {"raw_html": {"content": "<h1>Café</h1>"},
                     "final_url": "https://example.org/about", "status_code": 203},
            "meta": {"requestId": "abc"},
        }).encode())


class MiddlewareTest(TestCase):
    def test_integration(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        middleware = PrefetchMiddleware("test", f"http://127.0.0.1:{server.server_port}")
        loop = reactor._asyncioEventloop
        reactor.getThreadPool().start()
        self.addCleanup(reactor.getThreadPool().stop)
        url = "https://example.org/"
        self.assertIsNone(loop.run_until_complete(middleware.process_request(Request(url))))
        request = Request(url, meta={"prefetch": {"mobile": True}})
        response = loop.run_until_complete(middleware.process_request(request))
        self.assertEqual(server.call, ("/scrape", "test", {
            "url": url, "mobile": True, "formats": ["raw_html"],
        }))
        self.assertEqual(response.css("h1::text").get(), "Café")
        self.assertEqual(response.meta["prefetch_meta"]["requestId"], "abc")
        self.assertEqual(response.status, 203)
        self.assertEqual(response.url, url + "about")
        self.assertNotIn("X-API-Key", request.headers)
        with self.assertRaises(IgnoreRequest):
            middleware._response(request, {"success": False})
