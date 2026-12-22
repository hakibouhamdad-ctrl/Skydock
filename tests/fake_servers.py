"""Serveurs HTTP factices (Ollama, OpenAI, Anthropic) pour tester les fournisseurs de bout en bout."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def start(handler_cls):
    srv = HTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class Base(BaseHTTPRequestHandler):
    requests: list = []

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}


def make_ollama(color_answers=None, vision_models=("llava:7b",), text_models=("llama3.2:3b",), loaded=("llava:7b",)):
    seen = []

    class H(Base):
        requests = seen

        def do_GET(self):
            if self.path == "/api/version":
                return self._send(200, {"version": "0.9.0"})
            if self.path == "/api/tags":
                return self._send(200, {"models": [{"name": n, "size": 4_000_000_000, "details": {"parameter_size": "7B", "quantization_level": "Q4"}}
                                                   for n in (*vision_models, *text_models)]})
            if self.path == "/api/ps":
                return self._send(200, {"models": [{"name": n} for n in loaded]})
            self._send(404, {"error": "nope"})

        def do_POST(self):
            b = self._body(); seen.append((self.path, b))
            if self.path == "/api/show":
                caps = ["completion", "vision"] if b["model"] in vision_models else ["completion"]
                return self._send(200, {"capabilities": caps})
            if self.path == "/api/chat":
                if b["model"] not in (*vision_models, *text_models):
                    return self._send(404, {"error": "model not found"})
                has_img = any(m.get("images") for m in b["messages"])
                answer = (color_answers or (lambda m, has: "red" if has else "no image"))(b, has_img)
                return self._send(200, {"message": {"role": "assistant", "content": answer}})
            self._send(404, {"error": "nope"})
    return H, seen


def make_openai(api_key="sk-test-123456789012", answer=None):
    seen = []

    class H(Base):
        def _auth(self):
            if self.headers.get("Authorization") != f"Bearer {api_key}":
                self._send(401, {"error": {"message": "invalid api key"}}); return False
            return True

        def do_GET(self):
            if not self._auth():
                return
            self._send(200, {"data": [{"id": "gpt-vision"}, {"id": "gpt-text"}]})

        def do_POST(self):
            if not self._auth():
                return
            b = self._body(); seen.append(b)
            a = answer(b) if answer else "ok"
            self._send(200, {"choices": [{"message": {"content": a}}]})
    return H, seen


def make_anthropic(api_key="sk-ant-test-123456789", answer=None):
    seen = []

    class H(Base):
        def do_GET(self):
            if self.headers.get("x-api-key") != api_key:
                return self._send(401, {"error": {"message": "bad key"}})
            self._send(200, {"data": [{"id": "claude-x", "display_name": "Claude X"}]})

        def do_POST(self):
            if self.headers.get("x-api-key") != api_key or not self.headers.get("anthropic-version"):
                return self._send(401, {"error": {"message": "bad key"}})
            b = self._body(); seen.append(b)
            self._send(200, {"content": [{"type": "text", "text": answer(b) if answer else "ok"}]})
    return H, seen
