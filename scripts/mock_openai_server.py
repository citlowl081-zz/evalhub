from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATS = {"chat": 0, "embedding": 0}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/stats":
            self._json(200, STATS)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        if self.path.endswith("/chat/completions"):
            STATS["chat"] += 1
            self._json(
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {"score": 1.0, "reason": "mock judge"}
                                )
                            }
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                    },
                },
            )
            return
        if self.path.endswith("/embeddings"):
            STATS["embedding"] += 1
            texts = payload.get("input", [])
            if isinstance(texts, str):
                texts = [texts]
            self._json(
                200,
                {
                    "data": [
                        {
                            "index": index,
                            "embedding": [
                                float(len(text)),
                                float(text.count("退款")),
                                float(text.count("配送")),
                            ],
                        }
                        for index, text in enumerate(texts)
                    ]
                },
            )
            return
        self._json(404, {"error": "not found"})

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        del format, args


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=59090)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
