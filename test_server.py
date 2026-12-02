import json
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import BoundedSemaphore, Thread
from unittest.mock import patch

from server import Handler, MAX_BODY, PRIMARY


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, method, path, body=None, headers=None):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            client.request(method, path, body, headers or {})
            response = client.getresponse()
            return response.status, response.read()
        finally:
            client.close()

    def classify(self, body=None, **headers):
        return self.request("POST", "/api/classify", body, {"Content-Type": "application/json", **headers})

    def test_health_and_demo_assets(self):
        self.assertEqual(self.request("GET", "/healthz"), (200, b'{"status": "ok"}'))
        self.assertEqual(self.request("GET", "/")[0], 200)
        status, image = self.request("GET", "/images/broken_tablets.jpg")
        self.assertEqual(status, 200)
        self.assertTrue(image.startswith(b"\xff\xd8"))
        status, models = self.request("GET", "/api/models")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(models)["default"], PRIMARY)

    def test_invalid_and_oversize_requests(self):
        for body in (b"[]", b'{"image": 1}', b"{oops"):
            with self.subTest(body=body):
                self.assertEqual(self.classify(body)[0], 400)
        for length, expected in (("-1", 400), (str(MAX_BODY + 1), 413)):
            with self.subTest(length=length):
                status, _ = self.classify(**{"Content-Length": length})
                self.assertEqual(status, expected)

    @patch("server.call_jev")
    def test_unsupported_content_type_and_busy_server(self, call_jev):
        payload = b'{"text": "The tablets arrived broken."}'
        status, _ = self.request("POST", "/api/classify", payload, {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        with patch.object(Handler, "classification_slots", BoundedSemaphore(1)) as slots, slots:
            self.assertEqual(self.classify(payload)[0], 503)
            self.assertEqual(self.request("GET", "/healthz")[0], 200)
        call_jev.assert_not_called()

    @patch("server.call_jev")
    def test_classification_and_upstream_errors(self, call_jev):
        call_jev.return_value = {"answers": {
            "adverse_event": {"noul": 0},
            "subcategory": {"choice": "broken_tablets"},
            "primary_category": {"confidence": 0.9},
            "sufficient_info": {"noul": 0.9},
        }}
        payload = b'{"text": "The tablets arrived broken."}'
        status, result = self.classify(payload)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(result)["route"], "QA_REVIEW")

        call_jev.side_effect = ValueError("private upstream details")
        status, result = self.classify(payload)
        self.assertEqual(status, 502)
        self.assertEqual(json.loads(result)["error"], "The decision model did not answer.")
