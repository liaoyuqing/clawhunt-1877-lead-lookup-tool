"""Tool registry.

A tool registers a JSON schema for the model plus a Python callable that returns
a plain dict. Registration is explicit (import side effect is avoided) so tests
can assert the registry contents without a database.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict]
    char_budget: int = 3000
    read_only: bool = True
    tags: tuple[str, ...] = field(default_factory=tuple)

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


TOOL_REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in TOOL_REGISTRY:
        raise ValueError("duplicate tool name: " + spec.name)
    TOOL_REGISTRY[spec.name] = spec
    return spec


def tool_schemas() -> list[dict]:
    return [spec.schema() for spec in TOOL_REGISTRY.values()]


def get_tool(name: str) -> ToolSpec | None:
    return TOOL_REGISTRY.get(name)
