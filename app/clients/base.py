"""Shared client plumbing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import Settings
from ..errors import UpstreamUnavailable


class UpstreamClient(Protocol):
    def fetch_lead(self, lead_id): ...
    def list_leads(self, **kwargs): ...
    def fetch_follow_ups(self, lead_id, limit: int): ...
    def fetch_latest_confirmed_note(self, lead_id): ...


@dataclass
class HttpCaller:
    """Thin wrapper so both clients share timeout and error mapping."""

    base_url: str
    settings: Settings

    def get(self, path: str, params: dict | None = None) -> dict:
        headers = {"Accept": "application/json", "User-Agent": "lead-lookup-tool/1.0"}
        try:
            with httpx.Client(
                base_url=self.base_url.rstrip("/"),
                timeout=self.settings.outbound_timeout_seconds,
            ) as client:
                response = client.get(path, params=params or {}, headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:  # network, timeout, non-2xx
            raise UpstreamUnavailable(
                "上游服务不可用：" + type(exc).__name__,
                details={"upstream": self.base_url, "retryable": True},
            ) from exc
