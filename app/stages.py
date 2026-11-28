"""CRM stage dictionary (S2-CRM owns it; this is the local mirror used by stubs)."""

from __future__ import annotations

STAGES: dict[str, str] = {
    "new": "新线索",
    "contacted": "已联系",
    "qualified": "已确认需求",
    "visit_done": "已拜访",
    "proposal": "方案沟通",
    "negotiating": "商务谈判",
    "won": "已签约",
    "lost": "已流失",
}

STAGE_CODES = tuple(STAGES)
GRADES = ("A", "B", "C", "D")


def normalise_stage(value: str) -> str:
    key = (value or "").strip().lower()
    if key in STAGES:
        return key
    for code, label in STAGES.items():
        if label == (value or "").strip():
            return code
    return key
