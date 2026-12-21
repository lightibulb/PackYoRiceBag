"""P2RES §6: the CLI must capture the REAL Set-Cookie and replay it."""

from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar

_SPEC = importlib.util.spec_from_file_location(
    "purge_cli",
    Path(__file__).resolve().parents[3].parent / "scripts" / "purge_import_payloads.py",
)
assert _SPEC is not None and _SPEC.loader is not None
CLI = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(CLI)


class _Handler(BaseHTTPRequestHandler):
    seen: ClassVar[dict[str, str | None]] = {}
    fail_login: ClassVar[bool] = False

    def log_message(self, *args):  # silence
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        if self.path.startswith("/api/v1/auth/login"):
            type(self).seen["login_cookie"] = self.headers.get("Cookie")
            if type(self).fail_login:
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b'{"code":"iam.invalid_credentials"}')
                return
            body = json.dumps(
                {
                    "csrf_token": "tok",
                    "user_id": "uid",
                    "display_name": "Op",
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Set-Cookie", "pyrb_session=abc123; Path=/; HttpOnly")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        type(self).seen["purge_cookie"] = self.headers.get("Cookie")
        type(self).seen["purge_csrf"] = self.headers.get("x-csrf-token")
        body = json.dumps(
            {
                "older_than_days": 30,
                "abandonment_window_days": 90,
                "purged_count": 0,
                "jobs_examined": 0,
                "jobs_skipped": 0,
                "jobs_affected": 0,
                "abandoned_jobs_examined": 0,
                "abandoned_jobs_skipped": 0,
                "abandoned_jobs_expired": 0,
                "abandoned_rows_cleared": 0,
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_login_set_cookie_is_replayed_on_the_purge_request() -> None:
    _Handler.seen = {}
    _Handler.fail_login = False
    server, thread = _serve()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        opener = CLI.build_opener()
        status, body = CLI._post(
            opener,
            f"{base}/api/v1/auth/login",
            {"login_identity": "op", "password": "pw"},
            {"Content-Type": "application/json"},
        )
        assert status == 200
        assert "session_cookie" not in json.loads(body)
        csrf = json.loads(body)["csrf_token"]
        status, _ = CLI._post(
            opener,
            f"{base}/api/v1/mdm/imports/purge-payloads?org_id=x",
            None,
            {"x-csrf-token": csrf},
        )
        assert status == 200
        assert "pyrb_session=abc123" in (_Handler.seen.get("purge_cookie") or "")
        assert _Handler.seen.get("purge_csrf") == "tok"
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_invalid_credentials_fail_safely_without_leaking() -> None:
    _Handler.seen = {}
    _Handler.fail_login = True
    server, thread = _serve()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        opener = CLI.build_opener()
        status, body = CLI._post(
            opener,
            f"{base}/api/v1/auth/login",
            {"login_identity": "op", "password": "supersecret"},
            {"Content-Type": "application/json"},
        )
        assert status == 401
        assert "supersecret" not in body
        assert _Handler.seen.get("purge_cookie") is None
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_redirects_are_refused() -> None:
    opener = CLI.build_opener()
    handlers = [h for h in opener.handlers if isinstance(h, CLI.urllib.request.HTTPRedirectHandler)]
    assert handlers
    assert all(isinstance(h, CLI._NoRedirect) for h in handlers)
