"""Result shaping for the model: small, factual, under a hard character budget.

The tool's contract says "results stay under 3000 characters". That is enforced
here by measuring the serialised payload and dropping lowest-value rows first,
so the model never receives a truncated JSON fragment.
"""

from __future__ import annotations

import datetime as dt
import json

from .pii import pii_field

BUDGET_DEFAULT = 3000
ELLIPSIS = "…"


def iso(value: dt.datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat()


def days_since(value: dt.datetime | None, *, now: dt.datetime | None = None) -> int | None:
    if value is None:
        return None
    now = now or dt.datetime.now(tz=dt.timezone.utc)
    return max(0, (now - value).days)


def trim(text: str, limit: int) -> str:
    text = (text or "").strip().replace("\r", " ")
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + ELLIPSIS


def lead_row(row, budget_next_step: int = 60) -> dict:
    return {
        "lead_id": str(row.lead_id),
        "company": trim(row.company_name, 40),
        "grade": row.grade,
        "stage": row.stage,
        "last_contact_at": iso(row.last_contact_at),
        "no_follow_up_days": days_since(row.last_contact_at),
        "next_action": trim(row.next_action, budget_next_step),
    }


def payload_size(payload: dict) -> int:
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def fit_budget(payload: dict, budget: int) -> dict:
    """Shrink a list payload until it serialises under the character budget."""
    rows = payload.get("leads")
    if not isinstance(rows, list):
        return payload
    total = payload.get("total_matched", len(rows))
    while rows and payload_size(payload) > budget:
        rows.pop()
        payload["truncated"] = True
    payload["returned"] = len(rows)
    if payload["returned"] < total:
        payload["truncated"] = True
        payload.setdefault("hint", "结果超出长度上限，已按最近跟进时间优先截断；可加 grade / stage 过滤缩小范围")
    return payload


def detail_payload(
    *,
    lead,
    follow_ups,
    note,
    assessment,
    budget: int = BUDGET_DEFAULT,
    follow_up_summary_chars: int = 90,
) -> dict:
    payload: dict = {
        "mode": "detail",
        "lead": {
            "lead_id": str(lead.lead_id),
            "company": trim(lead.company_name, 60),
            "grade": lead.grade,
            "stage": lead.stage,
            "source": lead.source,
            "last_contact_at": iso(lead.last_contact_at),
            "next_action": trim(lead.next_action, 120),
            "contact": {
                **pii_field(lead.contact_name),
                "title": trim(lead.contact_title, 30),
            },
        },
        "recent_follow_ups": [
            {
                "happened_at": iso(item.happened_at),
                "channel": item.channel,
                "summary": trim(item.summary, follow_up_summary_chars),
                "next_step": trim(item.next_step, 60),
            }
            for item in follow_ups
        ],
        "confirmed_note": None,
        "ai_assessment": None,
    }
    if assessment is not None:
        payload["ai_assessment"] = {
            "suggested_grade": assessment.suggested_grade,
            "score": assessment.score,
            "rationale": trim(assessment.rationale, 120),
            "model_version": assessment.model_version,
        }
    if note is not None:
        payload["confirmed_note"] = {
            "held_at": iso(note.held_at),
            "confirmed_at": iso(note.confirmed_at),
            "needs": trim(note.needs, 200),
            "next_step": trim(note.next_step, 120),
        }
    else:
        payload["confirmed_note_note"] = "该线索暂无已复核确认的纪要；未确认草稿按规则不返回"
    if payload_size(payload) > budget:
        payload = _shrink_detail(payload, budget)
    return payload


def _shrink_detail(payload: dict, budget: int) -> dict:
    follow_ups = payload.get("recent_follow_ups") or []
    while follow_ups and payload_size(payload) > budget:
        follow_ups.pop()
    follow_ups = payload.get("recent_follow_ups") or []
    note = payload.get("confirmed_note")
    while payload_size(payload) > budget and follow_ups:
        follow_ups[-1]["summary"] = trim(follow_ups[-1]["summary"], 40)
        if payload_size(payload) <= budget:
            break
        follow_ups.pop()
    if payload_size(payload) > budget and note:
        note["needs"] = trim(note["needs"], 80)
    if payload_size(payload) > budget and payload.get("ai_assessment"):
        payload["ai_assessment"]["rationale"] = trim(payload["ai_assessment"]["rationale"], 40)
    payload["truncated"] = True
    return payload
