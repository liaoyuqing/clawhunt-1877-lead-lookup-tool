"""Parameter schema and validation for the lead_lookup tool.

The schema is the single source of truth: it is exported to the model as a
function definition and used by Pydantic for request validation, so a caller
asking for limit=50 is refused at the boundary instead of silently clamped.
"""

from __future__ import annotations

import enum
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..stages import GRADES, STAGE_CODES

LIMIT_DEFAULT = 10
LIMIT_MAX = 20
NO_FOLLOW_UP_MIN = 1
NO_FOLLOW_UP_MAX = 90


class Mode(str, enum.Enum):
    list = "list"
    detail = "detail"


class OwnerScope(str, enum.Enum):
    me = "me"
    team = "team"


Grade = Literal["A", "B", "C", "D"]
Limit = Annotated[int, Field(ge=1, le=LIMIT_MAX)]
NoFollowUpDays = Annotated[int, Field(ge=NO_FOLLOW_UP_MIN, le=NO_FOLLOW_UP_MAX)]


class LeadLookupParams(BaseModel):
    """Arguments accepted by lead_lookup.

    extra="forbid" keeps a typo (e.g. "limts") from being silently ignored and
    returning the default page as if nothing went wrong.
    """

    model_config = ConfigDict(extra="forbid", use_enum_values=True)

    mode: Mode = Mode.list
    owner: OwnerScope = OwnerScope.me
    grade: Grade | None = None
    stage: str | None = None
    no_follow_up_days: NoFollowUpDays | None = None
    limit: Limit = LIMIT_DEFAULT
    lead_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _check_mode(self):
        if self.mode == Mode.list.value:
            if self.lead_id is not None:
                raise ValueError("list 模式不接受 lead_id；查详情请用 mode=detail")
        else:
            if self.lead_id is None:
                raise ValueError("detail 模式必须提供 lead_id")
            # use_enum_values=True stores the plain string, so compare by value.
            if str(self.owner) == OwnerScope.team.value:
                raise ValueError("detail 模式不接受 owner=team")
            if self.grade is not None or self.stage is not None:
                raise ValueError("detail 模式不接受 grade / stage 过滤条件")
        if self.stage is not None:
            from ..stages import normalise_stage

            code = normalise_stage(self.stage)
            if code not in STAGE_CODES:
                raise ValueError(
                    "未知线索阶段 " + str(self.stage) + "；可选值：" + ", ".join(STAGE_CODES)
                )
            self.stage = code
        if self.grade is not None and self.grade not in GRADES:
            raise ValueError("未知分档 " + self.grade)
        return self

    @property
    def is_detail(self) -> bool:
        return self.mode == Mode.detail.value


def parameters_schema() -> dict:
    """JSON schema handed to the model (mirrors LeadLookupParams)."""
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "mode": {"type": "string", "enum": ["list", "detail"], "default": "list"},
            "owner": {
                "type": "string",
                "enum": ["me", "team"],
                "default": "me",
                "description": "me 仅本人；team 仅主管可用，返回所辖团队",
            },
            "grade": {"type": "string", "enum": ["A", "B", "C", "D"]},
            "stage": {"type": "string", "enum": list(STAGE_CODES)},
            "no_follow_up_days": {"type": "integer", "minimum": 1, "maximum": 90},
            "limit": {"type": "integer", "minimum": 1, "maximum": LIMIT_MAX, "default": LIMIT_DEFAULT},
            "lead_id": {"type": "string", "format": "uuid"},
        },
        "required": ["mode"],
    }
