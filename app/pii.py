"""PII marking and masking.

Contact names are personal data: the tool returns a masked display form and
flags the field with the platform marker so downstream renderers can redact it
again if they choose. The raw value is never put into the payload.
"""

from __future__ import annotations

PII_MARKER = "x-pii"


def mask_person(raw: str) -> str:
    """Keep the surname, hide the given name: 张明远 -> 张**."""
    name = (raw or "").strip()
    if not name:
        return ""
    if len(name) == 1:
        return name + "*"
    if len(name) <= 3:
        return name[0] + "*" * (len(name) - 1)
    return name[0] + "*" * (len(name) - 2) + name[-1]


def pii_field(value: str) -> dict:
    """Envelope used for every personal-data field in tool output."""
    return {"value": mask_person(value), "x-pii": True, "raw_length": len((value or "").strip())}


def mask_phone(raw: str) -> str:
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) < 7:
        return ""
    return digits[:3] + "****" + digits[-4:]
