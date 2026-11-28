"""S2-IAM stub.

The production integration point is a signed JWT issued by S2-IAM. For this
ticket the same identity object is derived from trusted gateway headers so the
tool can be built and tested before S2-IAM ships; see README section
"Upstream integration points". Never trust these headers on a public listener:
the gateway strips and re-signs them.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Mapping

from .errors import Unauthenticated

ROLE_SALES = "sales"
ROLE_MANAGER = "manager"
MANAGER_ROLES = frozenset({ROLE_MANAGER, "org_admin"})

H_USER = "x-iam-user-id"
H_ROLE = "x-iam-role"
H_ORG = "x-iam-org-id"
H_SITE = "x-iam-site-id"
H_SITES = "x-iam-managed-sites"
H_NAME = "x-iam-display-name"


@dataclass(frozen=True)
class Identity:
    user_id: uuid.UUID
    role: str
    org_id: uuid.UUID
    site_id: uuid.UUID
    managed_site_ids: tuple[uuid.UUID, ...]
    display_name: str = ""

    @property
    def is_manager(self) -> bool:
        return self.role in MANAGER_ROLES

    def can_see_site(self, site_id: uuid.UUID) -> bool:
        if site_id == self.site_id:
            return True
        return self.is_manager and site_id in self.managed_site_ids


def _uuid_header(headers: Mapping[str, str], key: str, required: bool = True) -> uuid.UUID | None:
    raw = (headers.get(key) or "").strip()
    if not raw:
        if required:
            raise Unauthenticated(f"缺少身份头 {key}，无法确认调用者身份")
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise Unauthenticated(f"身份头 {key} 不是合法 UUID") from exc


def identity_from_headers(headers: Mapping[str, str]) -> Identity:
    # Mapping lookups are case-insensitive for Starlette Headers, plain dicts are not.
    lowered = {str(k).lower(): v for k, v in headers.items()}
    user_id = _uuid_header(lowered, H_USER)
    org_id = _uuid_header(lowered, H_ORG)
    site_id = _uuid_header(lowered, H_SITE)
    role = (lowered.get(H_ROLE) or "").strip().lower()
    if not role:
        raise Unauthenticated("缺少身份头 " + H_ROLE)
    if role not in {ROLE_SALES, ROLE_MANAGER, "org_admin"}:
        raise Unauthenticated(f"未知角色 {role}")
    managed_raw = (lowered.get(H_SITES) or "").strip()
    managed: list[uuid.UUID] = []
    for chunk in managed_raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            managed.append(uuid.UUID(chunk))
        except ValueError as exc:
            raise Unauthenticated("身份头 " + H_SITES + " 含非法 UUID") from exc
    if site_id not in managed:
        managed.append(site_id)
    return Identity(
        user_id=user_id,
        role=role,
        org_id=org_id,
        site_id=site_id,
        managed_site_ids=tuple(dict.fromkeys(managed)),
        display_name=(lowered.get(H_NAME) or "").strip(),
    )
