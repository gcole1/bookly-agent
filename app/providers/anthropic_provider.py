"""Anthropic Messages API adapter (tool use)."""
from __future__ import annotations

import json
import os

from .base import AssistantTurn, ToolCall


def to_anthropic_messages(messages: list[dict]) -> list[dict]:
    """Internal format -> Anthropic content blocks.

    Anthropic requires tool results to come back as `tool_result` blocks inside a
    *user* message, and consecutive results for parallel calls must share one message.
    """
    out: list[dict] = []
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            blocks = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for tc in m.get("tool_calls", []):
                blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["input"]})
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def to_anthropic_tools(tools: list) -> list[dict]:
    out = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]
    if out:  # prompt caching: tools + system prompt are identical on every step of a conversation
        out[-1]["cache_control"] = {"type": "ephemeral"}
    return out


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str | None = None) -> None:
        import anthropic  # imported lazily so mock mode needs no SDK/key

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def complete(self, system: str, messages: list[dict], tools: list, context: dict | None = None) -> AssistantTurn:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=800,
            temperature=0.5,  # facts are pinned by tools; a little warmth and variety in the wording
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=to_anthropic_messages(messages),
            tools=to_anthropic_tools(tools),
        )
        text_parts, calls = [], []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, input=dict(block.input or {})))
        usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        return AssistantTurn(text="\n".join(text_parts).strip() or None, tool_calls=calls, usage=usage)
