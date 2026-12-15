"""One JSON door in front of the customs agent gateway.

EvalHub sends one POST and expects one JSON object. This process logs in,
opens one agent case, reads the event stream, and returns {"reply": "..."}.
It does not change the customs service.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import error, request


def assemble_sse(body: str) -> str:
    texts: dict[str, str] = {}
    prompt = ""
    failure = ""
    event_name = ""
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name, prompt, failure
        if not data_lines:
            event_name = ""
            return
        raw = "\n".join(data_lines)
        data_lines.clear()
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            event_name = ""
            return
        if not isinstance(obj, dict):
            event_name = ""
            return
        if event_name == "assistant_message":
            message_id = str(obj.get("message_id") or "")
            full_text = obj.get("full_text")
            if isinstance(full_text, str) and full_text:
                texts[message_id] = full_text
            else:
                texts[message_id] = texts.get(message_id, "") + str(obj.get("delta") or "")
        elif event_name == "user_prompt":
            prompt = str(obj.get("prompt") or prompt)
        elif event_name == "error":
            failure = str(obj.get("message") or obj.get("detail") or obj)
        event_name = ""

    for line in body.splitlines():
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif line == "":
            flush()
    flush()
    if failure and not any(texts.values()):
        raise RuntimeError(failure)
    answer = "\n".join(part for part in texts.values() if part.strip())
    return answer.strip() or prompt.strip()


def _request_json(method: str, url: str, payload: dict | None, token: str, timeout: float) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    call = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(call, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {url} failed: HTTP {exc.code} {detail[:300]}") from exc
    return json.loads(raw) if raw else {}


def _read_sse(url: str, payload: dict, token: str, timeout: float) -> str:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    call = request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    try:
        with request.urlopen(call, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"chat failed: HTTP {exc.code} {detail[:300]}") from exc
    return assemble_sse(body)


def ask_customs(question: str) -> str:
    base = (os.environ.get("CUSTOMS_GATEWAY_URL") or "http://127.0.0.1:8888").rstrip("/")
    username = (os.environ.get("CUSTOMS_USERNAME") or "").strip()
    password = os.environ.get("CUSTOMS_PASSWORD") or ""
    if not username or not password:
        raise RuntimeError("CUSTOMS_USERNAME and CUSTOMS_PASSWORD are required")
    timeout = float(os.environ.get("CUSTOMS_EVAL_TIMEOUT_SEC") or "300")
    login = _request_json(
        "POST",
        f"{base}/api/auth/login",
        {"username": username, "password": password},
        "",
        timeout,
    )
    token = str(login.get("token") or "")
    if not token:
        raise RuntimeError("customs login did not return a token")
    created = _request_json(
        "POST",
        f"{base}/api/agent/cases",
        {"title": "EvalHub评测"},
        token,
        timeout,
    )
    case_id = created.get("id")
    if case_id is None:
        raise RuntimeError("customs did not create a case")
    return _read_sse(
        f"{base}/api/agent/cases/{case_id}/chat",
        {"user_message": question, "deep_thinking": False},
        token,
        timeout,
    )


class BridgeHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        self._send(200, {"status": "ok"})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or "0")
        if length > 1_000_000:
            self._send(413, {"error": "body too large"})
            return
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(422, {"error": "body must be JSON"})
            return
        question = str(payload.get("user_message") or payload.get("message") or "").strip()
        if not question:
            self._send(422, {"error": "user_message is required"})
            return
        try:
            reply = ask_customs(question)
        except Exception as exc:  # noqa: BLE001
            self._send(502, {"error": type(exc).__name__})
            return
        self._send(200, {"reply": reply})

    def log_message(self, format: str, *args) -> None:
        print(f"customs-bridge {self.command} {self.path} {args[0] if args else ''}")

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    host = os.environ.get("CUSTOMS_BRIDGE_HOST") or "0.0.0.0"
    port = int(os.environ.get("CUSTOMS_BRIDGE_PORT") or "58990")
    server = ThreadingHTTPServer((host, port), BridgeHandler)
    print(f"customs json bridge listening on {host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
