"""Auth and settings API client."""

from __future__ import annotations

from web.clients.base import BaseClient


class AuthClient(BaseClient):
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
        return self._request("GET", "/api/v1/auth/google/url", auth=False)["url"]

    def me(self) -> dict:
        return self._request("GET", "/api/v1/auth/me")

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
