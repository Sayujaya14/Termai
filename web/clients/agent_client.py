"""Agent runs API client (REST + SSE)."""

from __future__ import annotations

import base64
import json
from typing import Iterator

import httpx

from web.clients.base import ApiError, BaseClient


class AgentClient(BaseClient):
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
            payload = self._request("POST", "/api/v1/runs/json", json={"task": task})
        return payload["run_id"]

    def iter_run_events(self, run_id: str) -> Iterator[tuple[str, str]]:
        url = f"{self.base_url}/api/v1/runs/{run_id}/events"
        headers = self._headers()
        with httpx.Client(timeout=None) as client:
            with client.stream("GET", url, headers=headers) as r:
                if r.status_code >= 400:
                    raise ApiError(r.status_code, r.read().decode())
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
        with httpx.Client(timeout=self.timeout) as client:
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
