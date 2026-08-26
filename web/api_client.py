"""
HTTP + SSE client for the Termai API gateway.

Used by the Streamlit web UI and optional CLI when TERMAI_API_URL is set.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any, Iterator

import httpx

DEFAULT_API_URL = "http://localhost:8000"
API_URL = os.getenv("TERMAI_API_URL", DEFAULT_API_URL).rstrip("/")
TIMEOUT = float(os.getenv("TERMAI_API_TIMEOUT", "120"))


class ApiError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class TermaiClient:
    def __init__(self, token: str | None = None, base_url: str | None = None):
        self.base_url = (base_url or API_URL).rstrip("/")
        self.token = token

    def _headers(self, *, auth: bool = True) -> dict[str, str]:
        headers: dict[str, str] = {}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        data: dict | None = None,
        files: dict | None = None,
        auth: bool = True,
    ) -> Any:
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=TIMEOUT) as client:
            r = client.request(
                method,
                url,
                json=json,
                params=params,
                data=data,
                files=files,
                headers=self._headers(auth=auth),
            )
        if r.status_code >= 400:
            detail = r.text
            try:
                detail = r.json().get("detail", detail)
            except Exception:
                pass
            raise ApiError(r.status_code, str(detail))
        if r.headers.get("content-type", "").startswith("application/json"):
            return r.json()
        return r.content

    # ── Auth ─────────────────────────────────────────────────────────────────

    def auth_ready(self) -> dict:
        return self._request("GET", "/api/v1/auth/ready", auth=False)

    def login(self, username: str, password: str) -> dict:
        return self._request(
            "POST",
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            auth=False,
        )

    def google_auth_url(self) -> str:
        data = self._request("GET", "/api/v1/auth/google/url", auth=False)
        return data["url"]

    def me(self) -> dict:
        return self._request("GET", "/api/v1/auth/me")

    # ── Settings ─────────────────────────────────────────────────────────────

    def get_llm_settings(self) -> dict:
        return self._request("GET", "/api/v1/settings/llm")

    def save_llm_settings(self, **kwargs) -> dict:
        return self._request("PUT", "/api/v1/settings/llm", json=kwargs)

    def test_llm_settings(self, **kwargs) -> dict:
        return self._request("POST", "/api/v1/settings/llm/test", json=kwargs)

    def clear_llm_settings(self) -> dict:
        return self._request("DELETE", "/api/v1/settings/llm")

    def get_theme(self) -> str:
        return self._request("GET", "/api/v1/settings/theme")["theme"]

    def save_theme(self, theme: str) -> dict:
        return self._request("PUT", "/api/v1/settings/theme", json={"theme": theme})

    # ── Memory ─────────────────────────────────────────────────────────────

    def list_tasks(self) -> list:
        return self._request("GET", "/api/v1/tasks")["tasks"]

    def clear_conversation(self) -> dict:
        return self._request("DELETE", "/api/v1/memory/conversation")

    def memory_stats(self) -> dict:
        return self._request("GET", "/api/v1/memory/stats")

    def sync_memory(self) -> dict:
        return self._request("POST", "/api/v1/memory/sync")

    # ── Persona ────────────────────────────────────────────────────────────

    def ensure_persona(self) -> dict:
        return self._request("POST", "/api/v1/persona/ensure")

    def list_persona_files(self) -> list:
        return self._request("GET", "/api/v1/persona")["files"]

    def read_persona_file(self, filename: str) -> str:
        return self._request("GET", f"/api/v1/persona/{filename}")["content"]

    def write_persona_file(self, filename: str, content: str) -> dict:
        return self._request(
            "PUT", f"/api/v1/persona/{filename}", json={"content": content}
        )

    def reset_persona_file(self, filename: str) -> dict:
        return self._request("POST", f"/api/v1/persona/{filename}/reset")

    # ── Skills ───────────────────────────────────────────────────────────────

    def list_builtin_skills(self) -> list:
        return self._request("GET", "/api/v1/skills/builtin")["skills"]

    def list_personal_skills(self) -> list:
        return self._request("GET", "/api/v1/skills/personal")["skills"]

    def read_skill_content(self, skill_id: str) -> str | None:
        data = self._request("GET", f"/api/v1/skills/content/{skill_id}")
        return data.get("content")

    def save_personal_skill(
        self,
        filename: str,
        content: str = "",
        *,
        title: str = "",
        when_to_use: str = "",
        steps_and_rules: str = "",
    ) -> str:
        if content:
            data = self._request(
                "PUT",
                f"/api/v1/skills/personal/{filename}",
                json={"content": content},
            )
        else:
            data = self._request(
                "POST",
                "/api/v1/skills/personal",
                json={
                    "filename": filename,
                    "title": title,
                    "when_to_use": when_to_use,
                    "steps_and_rules": steps_and_rules,
                },
            )
        return data["skill_id"]

    def delete_personal_skill(self, filename: str) -> dict:
        return self._request("DELETE", f"/api/v1/skills/personal/{filename}")

    def copy_builtin_to_personal(self, builtin_filename: str) -> str:
        data = self._request(
            "POST", f"/api/v1/skills/personal/copy/{builtin_filename}"
        )
        return data["skill_id"]

    # ── Agent runs ─────────────────────────────────────────────────────────

    def create_run(
        self,
        task: str,
        upload: tuple[str, bytes] | None = None,
    ) -> str:
        if upload:
            name, data = upload
            payload = self._request(
                "POST",
                "/api/v1/runs/json",
                json={
                    "task": task,
                    "upload_filename": name,
                    "upload_data_b64": base64.b64encode(data).decode("ascii"),
                },
            )
        else:
            payload = self._request(
                "POST",
                "/api/v1/runs/json",
                json={"task": task},
            )
        return payload["run_id"]

    def iter_run_events(self, run_id: str) -> Iterator[tuple[str, str]]:
        """Yield (event_type, content) from SSE stream."""
        url = f"{self.base_url}/api/v1/runs/{run_id}/events"
        headers = self._headers()
        with httpx.Client(timeout=None) as client:
            with client.stream("GET", url, headers=headers) as r:
                if r.status_code >= 400:
                    body = r.read().decode()
                    raise ApiError(r.status_code, body)
                event_type = "message"
                data_lines: list[str] = []
                for line in r.iter_lines():
                    if line is None:
                        continue
                    if line == "":
                        if data_lines:
                            raw = "\n".join(data_lines)
                            try:
                                content = json.loads(raw)
                            except json.JSONDecodeError:
                                content = raw
                            if event_type == "stream_end":
                                return
                            if event_type != "ping":
                                yield event_type, content if isinstance(content, str) else str(content)
                        event_type = "message"
                        data_lines = []
                        continue
                    if line.startswith("event:"):
                        event_type = line[6:].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].strip())

    def download_run(self, run_id: str) -> tuple[bytes, str] | None:
        url = f"{self.base_url}/api/v1/runs/{run_id}/download"
        with httpx.Client(timeout=TIMEOUT) as client:
            r = client.get(url, headers=self._headers())
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise ApiError(r.status_code, r.text)
        filename = "outputs.zip"
        cd = r.headers.get("content-disposition", "")
        if "filename=" in cd:
            filename = cd.split("filename=", 1)[-1].strip('"')
        return r.content, filename
