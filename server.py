"""Web demo for complaint triage with OpenRouter decision models.

Usage: OPENROUTER_API_KEY=sk-or-v1-... python server.py   then open http://127.0.0.1:8765
The key stays on this server; the browser never sees it.
"""
import json
import os
import re
import signal
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Thread

from classify import call_jev, route

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", 8765))
ROOT = Path(__file__).resolve().parent
PRIMARY = "perplexity/pplx-decider-v1.3:free"  # best on the 40-complaint benchmark, see report.md
FALLBACK = "typesafe/jev-1.14"
MODELS = [PRIMARY, FALLBACK, "openai/gpt-6-luna-decisions", "google/gemini-decision-1", "liquid/d1", "cloudflare/clef-flash"]
MAX_BODY = 8 * 1024 * 1024
KEY = os.environ.get("OPENROUTER_API_KEY")


class InvalidComplaint(ValueError):
    pass


def classify(payload):
    if not isinstance(payload, dict):
        raise InvalidComplaint("Send a JSON object.")
    text = str(payload.get("text") or "").strip()[:4000]
    image = payload.get("image") or ""
    product = str(payload.get("product_type") or "medicine")[:40]
    model = payload.get("model") if payload.get("model") in MODELS else PRIMARY
    if not isinstance(image, str) or (
        image and not re.fullmatch(r"data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+", image)
    ):
        raise InvalidComplaint("Photo must be a PNG or JPEG.")
    if not text and not image:
        raise InvalidComplaint("Describe the complaint or add a photo.")
    state = [f"Customer complaint about {product}:"]
    if text:
        state.append(text)
    if image:
        state += ["Photo attached by the customer:", {"type": "image_url", "image_url": {"url": image}}]
    start, used = time.time(), model
    try:
        resp = call_jev({"id": model}, KEY, model=model, state=state)
    except Exception:
        if model == FALLBACK:
            raise
        used = FALLBACK
        resp = call_jev({"id": FALLBACK}, KEY, model=FALLBACK, state=state)
    r, reasons = route(text, resp["answers"])
    return {"model": used, "fallback": used != model, "answers": resp["answers"], "route": r, "reasons": reasons,
            "cost": resp.get("usage", {}).get("cost"), "ms": round((time.time() - start) * 1000)}


class Handler(BaseHTTPRequestHandler):
    timeout = 15
    classification_slots = BoundedSemaphore(4)

    def log_request(self, code="-", size="-"):
        print(json.dumps({"event": "request", "status": code}), flush=True)

    def log_error(self, format, *args):
        print(json.dumps({"event": "http_error"}), flush=True)

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":
            return self.send(200, {"status": "ok"})
        if path == "/":
            return self.send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/models":
            return self.send(200, {"models": MODELS, "default": PRIMARY})
        m = re.fullmatch(r"/images/([\w-]+\.jpg)", path)
        if m:
            image = ROOT / "images" / m[1]
            if image.is_file():
                return self.send(200, image.read_bytes(), "image/jpeg")
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/api/classify":
            return self.send(404, {"error": "Not found"})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Use Content-Type: application/json."})
        if not self.classification_slots.acquire(blocking=False):
            return self.send(503, {"error": "Classification is busy. Try again shortly."})
        try:
            self.handle_classification()
        finally:
            self.classification_slots.release()

    def handle_classification(self):
        length = self.headers.get("Content-Length", "0")
        if not re.fullmatch(r"[0-9]{1,10}", length):
            return self.send(400, {"error": "Invalid Content-Length."})
        size = int(length)
        if size > MAX_BODY:
            return self.send(413, {"error": "Photo too large. Use one under 6 MB."})
        try:
            body = self.rfile.read(size)
        except TimeoutError:
            return self.send(408, {"error": "Request body timed out."})
        if len(body) != size:
            return self.send(400, {"error": "Incomplete request body."})
        try:
            payload = json.loads(body or b"{}")
        except (ValueError, RecursionError):
            return self.send(400, {"error": "Invalid JSON."})
        try:
            result = classify(payload)
        except InvalidComplaint as e:
            return self.send(400, {"error": str(e)})
        except Exception as e:
            print(json.dumps({"event": "upstream_error", "type": type(e).__name__}), flush=True)
            return self.send(502, {"error": "The decision model did not answer."})
        self.send(200, result)


if __name__ == "__main__":
    if not KEY:
        raise SystemExit("Set OPENROUTER_API_KEY first.")
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        server.daemon_threads = False
        signal.signal(signal.SIGTERM, lambda *_: Thread(target=server.shutdown).start())
        print(json.dumps({"event": "listening", "host": HOST, "port": server.server_port}), flush=True)
        server.serve_forever()
