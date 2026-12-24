"""Provider interface: one method, provider-agnostic messages in, one assistant turn out.

Keeping this seam thin is what lets the orchestrator, tools and guardrails stay
identical across Anthropic, OpenAI and the offline mock.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class AssistantTurn:
    text: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, messages: list[dict], tools: list, context: dict | None = None) -> AssistantTurn:
        ...
