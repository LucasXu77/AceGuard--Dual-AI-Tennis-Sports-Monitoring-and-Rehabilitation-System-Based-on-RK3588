#!/usr/bin/env python3
import json, sys, traceback
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request

RKLLM = "http://127.0.0.1:8080/rkllm_chat"

class Proxy(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            msgs = body.get("messages", [])

            # RKLLM model only has ~500 token context.
            # Strategy: keep only the last user message + a short system prompt.
            slim = []
            for m in msgs:
                role = m.get("role", "")
                content = str(m.get("content", ""))
                if role == "system":
                    # Keep only first 200 chars of system prompt
                    slim.append({"role": "system", "content": content[:200]})
                elif role == "user":
                    # Keep only the last user message
                    slim = [m for m in slim if m["role"] != "user"]
                    slim.append({"role": "user", "content": content[:600]})

            # If no user message, use the last message
            if not any(m["role"] == "user" for m in slim):
                slim.append({"role": "user", "content": "hi"})

            payload = json.dumps({"messages": slim, "max_tokens": 256, "temperature": 0.7}).encode()
            req = urllib.request.Request(RKLLM, data=payload,
                headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = json.loads(r.read())
                answer = data["choices"][-1]["message"]["content"]
            except urllib.error.HTTPError:
                # Retry with even shorter message
                tiny = [{"role": "user", "content": slim[-1]["content"][:200] if slim else "hi"}]
                try:
                    payload2 = json.dumps({"messages": tiny, "max_tokens": 128, "temperature": 0.7}).encode()
                    req2 = urllib.request.Request(RKLLM, data=payload2, headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req2, timeout=60) as r2:
                        data2 = json.loads(r2.read())
                    answer = data2["choices"][-1]["message"]["content"]
                except:
                    answer = "[LLM busy, try again]"
            except Exception:
                answer = "[LLM error]"

            resp = {
                "id": "proxy", "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": answer}, "finish_reason": "stop"}]
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(resp).encode())
        except Exception:
            try:
                err = {"id": "proxy", "object": "chat.completion", "choices": [{"index": 0, "message": {"role": "assistant", "content": "[Proxy error]"}, "finish_reason": "stop"}]}
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(err).encode())
            except:
                pass

    def do_GET(self):
        models = {"object": "list", "data": [{"id": "local-qwen", "object": "model"}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(models).encode())

    def log_message(self, *a): pass

HTTPServer(("127.0.0.1", 8081), Proxy).serve_forever()