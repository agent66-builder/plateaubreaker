"""Hevy API client: OAuth (for other users) + personal API key.

Docs: https://developers.hevy.com/authentication
Scopes used: read-workout, read-exercise, modify-routine (only after
the user approves a plan - see engine.routine_payload).
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

# Env overrides exist for hosts whose free tier blocks direct Hevy egress
# (e.g. PythonAnywhere allowlist pending): point these at a keyed proxy.
API = os.environ.get("HEVY_API_BASE", "https://api.hevyapp.com").rstrip("/")
AUTH = "https://hevy.com/oauth/authorize"
TOKEN = os.environ.get("HEVY_TOKEN_URL", "https://hevy.com/api/token")
PROXY_KEY = os.environ.get("HEVY_PROXY_KEY", "")


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    q = urllib.parse.urlencode({"client_id": client_id,
                                "redirect_uri": redirect_uri, "state": state})
    return f"{AUTH}?{q}"


def _post_form(url: str, fields: dict) -> dict:
    headers = {"Content-Type": "application/x-www-form-urlencoded",
               "User-Agent": "PlateauBreaker/1.0"}
    if PROXY_KEY:
        headers["x-proxy-key"] = PROXY_KEY
    req = urllib.request.Request(
        url, data=urllib.parse.urlencode(fields).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def exchange_code(code: str, client_id: str, client_secret: str) -> dict:
    return _post_form(TOKEN, {"grant_type": "authorization_code", "code": code,
                              "client_id": client_id, "client_secret": client_secret})


def refresh(refresh_token: str, client_id: str, client_secret: str) -> dict:
    return _post_form(TOKEN, {"grant_type": "refresh_token",
                              "refresh_token": refresh_token,
                              "client_id": client_id, "client_secret": client_secret})


class HevyClient:
    def __init__(self, access_token: str | None = None,
                 api_key: str | None = None):
        self.access_token = access_token
        self.api_key = api_key or os.environ.get("HEVY_API_KEY")

    def _headers(self):
        if self.access_token:
            h = {"Authorization": f"Bearer {self.access_token}",
                 "Accept": "application/json"}
        else:
            h = {"api-key": self.api_key or "", "Accept": "application/json"}
        if PROXY_KEY:
            h["x-proxy-key"] = PROXY_KEY
        h["User-Agent"] = "PlateauBreaker/1.0"
        return h

    def _get(self, path: str) -> dict:
        req = urllib.request.Request(API + path, headers=self._headers())
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)

    def workouts(self, max_pages: int = 30) -> list:
        """All workouts, newest first. pageSize is capped at 10 by Hevy."""
        out, page = [], 1
        while page <= max_pages:
            data = self._get(f"/v1/workouts?page={page}&pageSize=10")
            batch = data.get("workouts", [])
            out.extend(batch)
            if page >= data.get("page_count", page) or not batch:
                break
            page += 1
        return out

    def exercise_templates(self, max_pages: int = 20) -> list:
        """Full exercise catalog (built-in + custom), for resolving
        template IDs by title. pageSize cap is 100 for this endpoint."""
        out, page = [], 1
        while page <= max_pages:
            data = self._get(
                f"/v1/exercise_templates?page={page}&pageSize=100")
            batch = data.get("exercise_templates", [])
            out.extend(batch)
            if page >= data.get("page_count", page) or not batch:
                break
            page += 1
        return out

    def create_routine(self, payload: dict) -> dict:
        req = urllib.request.Request(
            API + "/v1/routines", data=json.dumps(payload).encode(),
            headers={**self._headers(), "Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
