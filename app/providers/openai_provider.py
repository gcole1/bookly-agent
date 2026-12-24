"""OpenAI Chat Completions adapter (function calling)."""
from __future__ import annotations

import json
import os

from .base import AssistantTurn, ToolCall


def to_openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            msg: dict = {"role": "assistant", "content": m.get("content") or None}
            if m.get("tool_calls"):
                msg["tool_calls"] = [
                    {"id": tc["id"], "type": "function",
                     "function": {"name": tc["name"], "arguments": json.dumps(tc["input"])}}
                    for tc in m["tool_calls"]
                ]
            out.append(msg)
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
    return out


def to_openai_tools(tools: list) -> list[dict]:
    return [{"type": "function",
             "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
            for t in tools]


class OpenAIProvider:
    name = "openai"

    def __init__(self, model: str | None = None) -> None:
        import openai

        self.client = openai.OpenAI()  # reads OPENAI_API_KEY
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4.1")

    def complete(self, system: str, messages: list[dict], tools: list, context: dict | None = None) -> AssistantTurn:
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=0.5,
            messages=to_openai_messages(system, messages),
            tools=to_openai_tools(tools),
        )
        msg = resp.choices[0].message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, input=args))
        usage = {}
        if resp.usage:
            usage = {"input_tokens": resp.usage.prompt_tokens, "output_tokens": resp.usage.completion_tokens}
        return AssistantTurn(text=(msg.content or "").strip() or None, tool_calls=calls, usage=usage)
