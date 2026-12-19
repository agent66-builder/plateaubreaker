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

API = "https://api.hevyapp.com"
AUTH = "https://hevy.com/oauth/authorize"
TOKEN = "https://hevy.com/api/token"


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    q = urllib.parse.urlencode({"client_id": client_id,
                                "redirect_uri": redirect_uri, "state": state})
    return f"{AUTH}?{q}"


def _post_form(url: str, fields: dict) -> dict:
    req = urllib.request.Request(
        url, data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"})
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
            return {"Authorization": f"Bearer {self.access_token}",
                    "Accept": "application/json"}
        return {"api-key": self.api_key or "", "Accept": "application/json"}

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

    def create_routine(self, payload: dict) -> dict:
        req = urllib.request.Request(
            API + "/v1/routines", data=json.dumps(payload).encode(),
            headers={**self._headers(), "Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
