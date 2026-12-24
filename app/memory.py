"""Conversation memory.

Two kinds of memory, on purpose:
  * `messages`: the transcript the LLM sees (provider-agnostic format, see below).
  * `case`: structured facts the *code* relies on for guardrails. The LLM can't
    write to it directly; only tools can. E.g. which orders this customer has
    been verified for, and which return previews are waiting for a "yes".

Internal message format (converted per provider in app/providers/):
  {"role": "user", "content": str}
  {"role": "assistant", "content": str | None, "tool_calls": [{"id", "name", "input"}]}
  {"role": "tool", "tool_call_id": str, "name": str, "content": str (JSON)}
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Customer:
    customer_id: str
    name: str
    email: str
    address: str = ""
    member_since: str = ""
    favorite_genres: str = ""

    @property
    def first_name(self) -> str:
        return self.name.split()[0]


@dataclass
class CaseState:
    verified_order_ids: set[str] = field(default_factory=set)
    # confirmation_id -> {"order_id", "items", "refund_amount", "issued_turn", "expires_at", ...}
    # Only one preview is active at a time: a new preview replaces the old one.
    pending_returns: dict[str, dict[str, Any]] = field(default_factory=dict)
    completed_returns: list[dict[str, Any]] = field(default_factory=list)
    # confirmation_id -> result, so a double click or retry returns the same answer
    completed_by_confirmation: dict[str, dict[str, Any]] = field(default_factory=dict)
    escalation_ticket: str | None = None


@dataclass
class Session:
    session_id: str
    customer: Customer | None  # None = guest (not signed in)
    messages: list[dict[str, Any]] = field(default_factory=list)
    case: CaseState = field(default_factory=CaseState)
    turn: int = 0  # increments on every customer message
    voice: bool = False
    profile: str = ""  # the customer profile last shown to the model (also counts as evidence)
    # One message at a time per conversation: a double-send can't run two agent loops at once.
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    @property
    def signed_in(self) -> bool:
        return self.customer is not None


class SessionStore:
    """In-memory store. Production: Redis/Postgres keyed by conversation id."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, customer: Customer | None) -> Session:
        s = Session(session_id=uuid.uuid4().hex[:12], customer=customer)
        self._sessions[s.session_id] = s
        return s

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)
