"""PlateauBreaker server (stdlib only).

  python3 app.py            # http://localhost:8787, demo mode included

Live mode needs an OAuth app from https://developers.hevy.com/apps :
  HEVY_CLIENT_ID=... HEVY_CLIENT_SECRET=... \
  HEVY_REDIRECT_URI=https://your-host/oauth/callback python3 app.py
Scopes: read-workout, read-exercise, modify-routine.
Tokens live in server memory only; nothing is persisted or logged.
"""
from __future__ import annotations

import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from plateaubreaker import engine, hevy_client
from plateaubreaker.demo_data import demo_workouts

CLIENT_ID = os.environ.get("HEVY_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("HEVY_CLIENT_SECRET", "")
REDIRECT = os.environ.get("HEVY_REDIRECT_URI", "http://localhost:8787/oauth/callback")
SESSIONS: dict = {}   # sid -> {access_token, refresh_token, username}
STATES: set = set()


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
                return SESSIONS.get(part.strip()[4:])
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
            STATES.add(state)
            self._send(b"", extra={"Location": hevy_client.authorize_url(
                CLIENT_ID, REDIRECT, state)}, status=302)
        elif url.path == "/oauth/callback":
            q = parse_qs(url.query)
            if q.get("state", [""])[0] not in STATES or "code" not in q:
                self._json({"message": "OAuth state mismatch or missing code."}, 400)
                return
            STATES.discard(q["state"][0])
            try:
                tok = hevy_client.exchange_code(q["code"][0], CLIENT_ID, CLIENT_SECRET)
            except Exception:
                self._json({"message": "Hevy token exchange failed. Try connecting again."}, 502)
                return
            sid = secrets.token_urlsafe(24)
            SESSIONS[sid] = tok
            self._send(b"", status=302, extra={
                "Location": "/", "Set-Cookie": f"sid={sid}; HttpOnly; Path=/; SameSite=Lax"})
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
            client.create_routine(report["routine_payload"])
        except Exception:
            self._json({"message": "Routine write failed; nothing was confirmed. Check Hevy before retrying."}, 502)
            return
        self._json({"message": "Routine written to your Hevy account. "
                    "Open Hevy and check your routines."})

    def log_message(self, *args):  # never log tokens or codes
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8787"))
    print(f"PlateauBreaker on http://localhost:{port} (demo mode ready)")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
