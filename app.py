"""PlateauBreaker server (stdlib only).

  python3 app.py            # http://localhost:8787, demo mode included

Live mode needs an OAuth app from https://developers.hevy.com/apps :
  HEVY_CLIENT_ID=... HEVY_CLIENT_SECRET=... \
  HEVY_REDIRECT_URI=https://your-host/oauth/callback python3 app.py
Scopes: read-workout, read-exercise, modify-routine.
OAuth state + session tokens are kept in a mode-600 JSON file
(HEVY_SESSION_FILE, default /tmp/plateaubreaker-sessions.json) so they
survive across WSGI workers/reloads on hosts like PythonAnywhere, where
each worker has its own memory. Tokens are never logged. On hosts where
/tmp is per-worker or wiped on reload, point HEVY_SESSION_FILE at a
persistent private path (e.g. ~/hevy-sessions.json).
"""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

try:
    import fcntl
except ImportError:  # non-POSIX fallback: in-process lock only
    fcntl = None

from plateaubreaker import engine, hevy_client
from plateaubreaker.demo_data import demo_workouts

CLIENT_ID = os.environ.get("HEVY_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("HEVY_CLIENT_SECRET", "")
REDIRECT = os.environ.get("HEVY_REDIRECT_URI", "http://localhost:8787/oauth/callback")

STATE_TTL = 600          # Hevy auth codes expire after 10 minutes
SESSION_TTL = 7 * 86400  # cookie/session lifetime; access token itself is shorter
_THREAD_LOCK = threading.Lock()
# In-memory fallback, used only if the session file cannot be read/written
# (e.g. read-only filesystem). Single-worker behaviour is unchanged then.
_MEM: dict = {"sessions": {}, "states": {}}


def _session_file() -> str:
    return os.environ.get(
        "HEVY_SESSION_FILE", "/tmp/plateaubreaker-sessions.json")


def _prune(data: dict, now: float) -> None:
    data["states"] = {k: v for k, v in data.get("states", {}).items()
                      if isinstance(v, (int, float)) and v > now}
    data["sessions"] = {
        k: v for k, v in data.get("sessions", {}).items()
        if isinstance(v, dict) and v.get("_exp", 0) > now}


@contextlib.contextmanager
def _locked_store():
    """Yield the store dict under an inter-process file lock.

    Mutations are written back atomically (temp file + os.replace,
    mode 600) when the block exits. Falls back to in-memory storage
    if the file is unusable, so demo mode never breaks.
    """
    path = _session_file()
    now = time.time()
    with _THREAD_LOCK:
        lock_fh = None
        parent = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(parent, mode=0o700, exist_ok=True)
            if fcntl is not None:
                lock_fh = open(path + ".lock", "a+")
                os.chmod(path + ".lock", 0o600)
                fcntl.flock(lock_fh, fcntl.LOCK_EX)
        except OSError:
            # Unusable filesystem: in-memory fallback for this process.
            _prune(_MEM, now)
            yield _MEM
            return
        try:
            try:
                with open(path) as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError("bad store")
            except (OSError, ValueError):
                data = {"sessions": {}, "states": {}}
            _prune(data, now)
            yield data
            _prune(data, time.time())
            try:
                fd, tmp = tempfile.mkstemp(dir=parent, prefix=".pb-sess-")
                try:
                    os.fchmod(fd, 0o600)
                    with os.fdopen(fd, "w") as f:
                        json.dump(data, f)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(tmp, path)
                    os.chmod(path, 0o600)
                except BaseException:
                    with contextlib.suppress(OSError):
                        os.unlink(tmp)
                    raise
            except OSError:
                # Keep the mutation at least for this worker.
                _MEM.clear()
                _MEM.update(data)
        finally:
            if lock_fh is not None:
                with contextlib.suppress(OSError):
                    fcntl.flock(lock_fh, fcntl.LOCK_UN)
                lock_fh.close()


def state_add(state: str) -> None:
    with _locked_store() as data:
        data["states"][state] = time.time() + STATE_TTL


def state_consume(state: str) -> bool:
    """Atomically check + discard a state (single-use, replay-proof)."""
    if not state:
        return False
    with _locked_store() as data:
        return data["states"].pop(state, None) is not None


def session_put(sid: str, tok: dict) -> None:
    entry = dict(tok)
    entry["_exp"] = time.time() + SESSION_TTL
    with _locked_store() as data:
        data["sessions"][sid] = entry


def session_get(sid: str):
    if not sid:
        return None
    with _locked_store() as data:
        entry = data["sessions"].get(sid)
        if not entry:
            return None
        return {k: v for k, v in entry.items() if k != "_exp"}


def report_for(workouts):
    report = engine.analyse(workouts)
    report["routine_payload"] = engine.routine_payload(report)
    return report


def page_html() -> bytes:
    with open(os.path.join(os.path.dirname(__file__), "web", "index.html")) as f:
        html = f.read()
    demo = json.dumps(report_for(demo_workouts()))
    return html.replace("__DEMO_JSON__", demo).encode()


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, ctype="text/html", status=200, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=200):
        self._send(json.dumps(obj).encode(), "application/json", status)

    def _session(self):
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            if part.strip().startswith("sid="):
                return session_get(part.strip()[4:])
        return None

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/healthz":
            self._json({"status": "ok", "oauth_configured": bool(CLIENT_ID)})
        elif url.path == "/":
            self._send(page_html())
        elif url.path == "/oauth/start":
            if not CLIENT_ID:
                self._json({"message": "OAuth app not configured on this "
                            "deployment yet. Demo mode is fully available."}, 503)
                return
            state = secrets.token_urlsafe(16)
            state_add(state)
            self._send(b"", extra={"Location": hevy_client.authorize_url(
                CLIENT_ID, REDIRECT, state)}, status=302)
        elif url.path == "/oauth/callback":
            q = parse_qs(url.query)
            if "code" not in q or not state_consume(q.get("state", [""])[0]):
                self._json({"message": "OAuth state mismatch or missing code."}, 400)
                return
            try:
                tok = hevy_client.exchange_code(q["code"][0], CLIENT_ID, CLIENT_SECRET)
            except Exception:
                self._json({"message": "Hevy token exchange failed. Try connecting again."}, 502)
                return
            sid = secrets.token_urlsafe(24)
            session_put(sid, tok)
            secure = "; Secure" if REDIRECT.startswith("https://") else ""
            self._send(b"", status=302, extra={
                "Location": "/",
                "Set-Cookie": f"sid={sid}; HttpOnly; Path=/; SameSite=Lax"
                              f"; Max-Age={SESSION_TTL}{secure}"})
        elif url.path == "/api/report":
            sess = self._session()
            if not sess:
                self._json(report_for(demo_workouts()))
                return
            client = hevy_client.HevyClient(access_token=sess["access_token"])
            try:
                self._json(report_for(client.workouts()))
            except Exception:
                self._json({"message": "Could not read Hevy workouts. Reconnect and retry."}, 502)
        else:
            self._json({"message": "not found"}, 404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/approve":
            self._json({"message": "not found"}, 404)
            return
        sess = self._session()
        if not sess:
            self._json({"message": "Demo mode: this is exactly the payload that "
                        "would be written. Connect Hevy to write it for real."})
            return
        client = hevy_client.HevyClient(access_token=sess["access_token"])
        try:
            report = report_for(client.workouts())
            payload = report["routine_payload"]
            starter = not payload["routine"]["exercises"]
            if starter:
                # No analysable history (e.g. brand-new account): build a
                # starter session from real catalog template IDs instead
                # of sending Hevy an empty routine it will reject.
                payload = engine.starter_routine_payload(
                    client.exercise_templates())
            if not payload["routine"]["exercises"]:
                self._json({"message": "No exercises could be matched in "
                            "the Hevy catalog, so nothing was written."}, 502)
                return
            client.create_routine(payload)
        except Exception as exc:
            code = getattr(exc, "code", None)
            suffix = f" (Hevy returned HTTP {code})" if code else ""
            self._json({"message": "Routine write failed; nothing was "
                        f"confirmed{suffix}. Check Hevy before retrying."}, 502)
            return
        self._json({"message": ("Starter routine written to your Hevy "
                    "account. Open Hevy, pick light weights, and log it."
                    if starter else
                    "Routine written to your Hevy account. "
                    "Open Hevy and check your routines.")})

    def log_message(self, *args):  # never log tokens or codes
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8787"))
    print(f"PlateauBreaker on http://localhost:{port} (demo mode ready)")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
