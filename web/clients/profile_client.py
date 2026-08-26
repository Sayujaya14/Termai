"""Persona and skills API client."""

from __future__ import annotations

from web.clients.base import BaseClient


class ProfileClient(BaseClient):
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

    def list_builtin_skills(self) -> list:
        return self._request("GET", "/api/v1/skills/builtin")["skills"]

    def list_personal_skills(self) -> list:
        return self._request("GET", "/api/v1/skills/personal")["skills"]

    def read_skill_content(self, skill_id: str) -> str | None:
        return self._request("GET", f"/api/v1/skills/content/{skill_id}").get("content")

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
        return self._request(
            "POST", f"/api/v1/skills/personal/copy/{builtin_filename}"
        )["skill_id"]
