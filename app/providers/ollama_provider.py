"""Local models through Ollama's native /api/chat endpoint (tool calling, no API key, no cost).

Uses the native endpoint rather than Ollama's OpenAI-compatible one so we can raise the
context window: the system prompt, procedures, customer profile and tool schemas don't fit
in Ollama's small default context, and a silently truncated prompt makes a model look dumb.
"""
from __future__ import annotations

import json
import os
import re
import uuid

import httpx

from .base import AssistantTurn, ToolCall

HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
# Non-thinking ("instruct") models first: Qwen3 "Thinking-2507" builds always reason before answering,
# which is slow and must be stripped. qwen3:8b/14b are hybrid and honour think=false.
PREFERRED = ["qwen3:30b-a3b-instruct", "qwen3:14b", "qwen3:8b", "qwen3:4b-instruct", "qwen2.5:14b", "qwen2.5:7b",
             "qwen3:4b", "llama3.1:8b"]
# Thinking-only builds can't switch reasoning off, but they do shorten it when asked. On a laptop every
# reasoning token costs ~30 ms, so this is the biggest latency lever short of a non-thinking model.
BRIEF_THINKING = ("\n\n# Speed\nThink very briefly: at most 3 short sentences of reasoning, then answer. "
                  "Customers are waiting in a live chat.")
THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def strip_thinking(text: str) -> str:
    """Remove Qwen3 reasoning from a reply.

    Depending on the Ollama version and model template, reasoning arrives as
    <think>...</think>, as text ending in a bare </think> (no opening tag), or as an
    unclosed <think> when output is cut off. The customer must never see any of it.
    """
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    text = THINK_RE.sub("", text)
    if "<think>" in text:
        text = text.split("<think>", 1)[0]
    return text.strip()


def available_models(timeout: float = 0.6) -> list[str]:
    try:
        r = httpx.get(f"{HOST}/api/tags", timeout=timeout)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def pick_model(models: list[str]) -> str | None:
    """Best tool-calling model the user has pulled (bigger Qwen first)."""
    for want in PREFERRED:
        for m in models:
            if m == want or m == want + ":latest" or m.startswith(want + "-") or m.startswith(want):
                return m
    return models[0] if models else None


def looks_like_reasoning(text: str) -> bool:
    t = text.strip().lower()
    return t.startswith(("okay", "ok,", "let me", "hmm", "alright", "first,", "the user", "so,", "wait")) or \
        " the user " in t[:400] or " the customer " in t[:400]


def to_ollama_messages(system: str, messages: list[dict], no_think: bool = False) -> list[dict]:
    """no_think adds Qwen3's documented soft switch, which works even on Ollama versions
    that ignore the API's think=false flag."""
    out: list[dict] = [{"role": "system", "content": system + ("\n/no_think" if no_think else "")}]
    last_user = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=-1)
    for i, m in enumerate(messages):
        if m["role"] == "user":
            content = m["content"] + (" /no_think" if no_think and i == last_user else "")
            out.append({"role": "user", "content": content})
        elif m["role"] == "assistant":
            msg: dict = {"role": "assistant", "content": m.get("content") or ""}
            if m.get("tool_calls"):
                msg["tool_calls"] = [{"function": {"name": tc["name"], "arguments": tc["input"]}}
                                     for tc in m["tool_calls"]]
            out.append(msg)
        elif m["role"] == "tool":
            out.append({"role": "tool", "content": m["content"], "tool_name": m.get("name", "")})
    return out


def to_ollama_tools(tools: list) -> list[dict]:
    return [{"type": "function", "function": {"name": t.name, "description": t.description,
                                              "parameters": t.input_schema}} for t in tools]


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str | None = None, client: httpx.Client | None = None) -> None:
        self.model = model or os.getenv("OLLAMA_MODEL") or pick_model(available_models(2.0)) or "qwen3:8b"
        self.client = client or httpx.Client(timeout=120)
        self.num_ctx = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
        # Thinking-only builds (e.g. qwen3:4b "Thinking-2507") reason no matter what. Once we see that,
        # ask Ollama to return the reasoning in its own field (think=True) so it never mixes into the reply.
        self.thinking_only = False

    def complete(self, system: str, messages: list[dict], tools: list, context: dict | None = None) -> AssistantTurn:
        body = {
            "model": self.model,
            "messages": to_ollama_messages(system + (BRIEF_THINKING if self.thinking_only else ""), messages),
            "tools": to_ollama_tools(tools),
            "stream": False,
            "think": self.thinking_only is True,  # False: answer directly. True only for thinking-only builds
            "options": {"num_ctx": self.num_ctx, "temperature": 0.5, "num_predict": 4096},
        }
        r = self.client.post(f"{HOST}/api/chat", json=body)
        if r.status_code == 400 and "think" in r.text:  # older Ollama without the think switch
            body.pop("think")
            r = self.client.post(f"{HOST}/api/chat", json=body)
        r.raise_for_status()
        data = r.json()
        msg = data.get("message", {})
        calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append(ToolCall(id="call_" + uuid.uuid4().hex[:10], name=fn.get("name", ""), input=args))
        raw = msg.get("content") or ""
        if not self.thinking_only and ("</think>" in raw or msg.get("thinking") or looks_like_reasoning(raw)):
            self.thinking_only = True  # this model ignores think=False: separate its reasoning from now on
        if "</think>" not in raw and data.get("done_reason") == "length" and looks_like_reasoning(raw):
            raw = ""  # ran out of room mid-thought: show a safe fallback, never the raw reasoning
        text = strip_thinking(raw)
        usage = {"input_tokens": data.get("prompt_eval_count", 0), "output_tokens": data.get("eval_count", 0)}
        return AssistantTurn(text=text or None, tool_calls=calls, usage=usage)
