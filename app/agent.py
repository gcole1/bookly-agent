"""The orchestrator: a plain tool-use loop with guardrails around it.

    customer msg -> [LLM decides] -> tool calls -> [tools enforce policy] -> results
                 -> [LLM writes reply] -> [grounding check] -> customer

No framework: every step is visible here and every step is traced so the UI
(and a reviewer) can see exactly why the agent said what it said.
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from .memory import Session
from .prompts import build_system_prompt
from .providers.base import AssistantTurn, Provider
from .tools import Toolbox

MAX_STEPS = 6  # tool-use iterations per customer message
SAFE_FALLBACK = ("I'm sorry, I'm having trouble with that right now. I can connect you with a member of our "
                 "support team. Would you like that?")

MONEY_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
ORDER_ID_RE = re.compile(r"\bBK-\d{5}\b", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def make_provider(name: str | None = None) -> Provider:
    name = (name or os.getenv("LLM_PROVIDER") or "auto").lower()
    if name == "auto":
        if os.getenv("ANTHROPIC_API_KEY"):
            name = "anthropic"
        elif os.getenv("OPENAI_API_KEY"):
            name = "openai"
        else:
            from .providers.ollama_provider import available_models
            name = "ollama" if available_models() else "mock"  # a local Qwen beats the scripted mock
    if name == "anthropic":
        from .providers.anthropic_provider import AnthropicProvider
        return AnthropicProvider()
    if name == "openai":
        from .providers.openai_provider import OpenAIProvider
        return OpenAIProvider()
    if name == "ollama":
        from .providers.ollama_provider import OllamaProvider
        return OllamaProvider()
    from .providers.mock_provider import MockProvider
    return MockProvider()


# "Where's my order?" with two or more undelivered orders and nothing that says which one:
# the code decides to clarify, and the model only words the question.
STATUS_Q = re.compile(r"\b(where|status|track(ing)?|arriv\w*|ship(ped|ping)?|deliver\w*|coming|eta|when|update)\b", re.I)
ORDER_WORD = re.compile(r"\b(order|package|parcel|book|delivery|shipment|stuff|purchase)\b", re.I)
ALL_ORDERS = re.compile(r"\b(all|every|both|orders|packages|books)\b", re.I)
STOP = {"the", "and", "of", "a", "an", "to", "in", "on", "for", "my", "with", "that", "this"}
OPEN_STATUSES = ("processing", "shipped")


def _order_hints(o: dict) -> set[str]:
    """Words that, if the customer used them, point at this specific order."""
    hints = {o["order_id"].lower(), o["order_id"].split("-")[-1]}
    for item in o["items"]:
        hints |= {w for w in re.findall(r"[a-z]+", item["title"].lower()) if len(w) >= 4 and w not in STOP}
        hints.add(item.get("format", "").lower())
    if o.get("carrier"):
        hints.add(o["carrier"].lower())
    if o.get("ship_to"):
        name, *rest = o["ship_to"].split(",")
        hints.add(name.split()[0].lower())
        if len(rest) >= 2:
            hints.add(rest[1].strip().split()[0].lower())
    if o.get("gift_note"):
        hints |= {"gift", "present", "birthday", "sister", "brother", "mom", "dad", "friend"}
    hints |= {"processing", "packed", "warehouse"} if o["status"] == "processing" else {"shipped", "transit", "tracking"}
    hints.discard("")
    return hints


def _describe(o: dict) -> str:
    titles = [i["title"] for i in o["items"]]
    title = titles[0] + (f" with {titles[1]}" if len(titles) == 2 else f" and {len(titles) - 1} more" if len(titles) > 2 else "")
    if o["status"] == "shipped":
        if o.get("ship_to"):
            name, *rest = o["ship_to"].split(",")
            city = rest[1].strip() if len(rest) >= 2 else ""
            return f"{title}, heading to {name.split()[0]}{' in ' + city if city else ''}"
        return f"{title}, which has shipped"
    return f"{title}, which is still being packed"


class Agent:
    def __init__(self, provider: Provider, toolbox: Toolbox | None = None) -> None:
        self.provider = provider
        self.toolbox = toolbox or Toolbox()

    # ------------------------------------------------------------------ public
    def respond(self, session: Session, user_text: str) -> dict[str, Any]:
        session.turn += 1
        session.messages.append({"role": "user", "content": user_text})
        trace: list[dict] = []
        session.profile = self.toolbox.customer_profile(session) or ""
        system = build_system_prompt(session, self.toolbox.db.today, session.profile)
        ctx = {"session_id": session.session_id, "signed_in": session.signed_in, "voice": session.voice,
               "customer_name": session.customer.name if session.customer else None,
               "customer_email": session.customer.email if session.customer else None,
               "favorite_genres": session.customer.favorite_genres if session.customer else None}

        clarify = self.ambiguous_order_question(session, user_text)
        if clarify:
            listing = "\n".join(f"- {o['order_id']}: {_describe(o)}" for o in clarify)
            system += ("\n\n# This turn: ask which order\nThe customer asked about an order without saying which one, "
                       f"and {len(clarify)} of their orders are not delivered yet:\n{listing}\n"
                       "Do NOT give any status, dates or tracking yet and call no tools. Reply with ONE short, friendly "
                       "question that names each of these orders so they can pick.")
            trace.append({"type": "guardrail", "name": "clarify_first", "status": "pass",
                          "detail": f"{len(clarify)} open orders and no order named: the agent must ask which one."})

        retried_grounding = False
        retried_clarify = False
        for _ in range(MAX_STEPS):
            turn = self._call_llm(system, session, ctx, trace)
            if turn is None:
                return self._finish(session, SAFE_FALLBACK, trace)

            if turn.tool_calls:
                session.messages.append({
                    "role": "assistant", "content": turn.text,
                    "tool_calls": [{"id": c.id, "name": c.name, "input": c.input} for c in turn.tool_calls],
                })
                for call in turn.tool_calls:
                    trace.append({"type": "tool_call", "name": call.name, "input": call.input})
                    result = self.toolbox.run(session, call.name, call.input)
                    trace.append({"type": "tool_result", "name": call.name, "output": result,
                                  "blocked": str(result.get("error", "")).startswith("BLOCKED")})
                    session.messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                                             "content": json.dumps(result)})
                continue

            reply = (turn.text or "").strip()
            if clarify and not self.asks_which(reply, clarify):
                if not retried_clarify:
                    retried_clarify = True
                    trace.append({"type": "guardrail", "name": "clarify_first", "status": "retry",
                                  "detail": "Draft answered about one order instead of asking which; asking model to revise."})
                    system += ("\n\n# Correction\nYour draft picked an order for the customer. Do not answer yet: "
                               "ask which of the listed orders they mean, naming each one, as a question.")
                    continue
                trace.append({"type": "guardrail", "name": "clarify_first", "status": "fallback",
                              "detail": "Model still answered without asking; using the standard clarifying question."})
                return self._finish(session, self.clarifying_question(clarify), trace)
            problems = self.ungrounded_claims(session, reply) + self.status_contradictions(session, reply)
            if problems and not retried_grounding:
                # Output guardrail: the draft cites numbers/orders no tool or customer provided.
                retried_grounding = True
                trace.append({"type": "guardrail", "name": "grounding_check", "status": "retry",
                              "detail": f"Draft mentioned unverified values {problems}; asking model to revise."})
                system = system + (
                    f"\n\n# Correction\nYour last draft had problems: {problems}. Those facts are not supported by "
                    "the order system or tool results. Rewrite using only facts from the customer profile and tool "
                    "results (processing = not shipped yet). If you need a fact, call the tool first.")
                continue
            if problems:
                trace.append({"type": "guardrail", "name": "grounding_check", "status": "fallback",
                              "detail": f"Still unverified after retry: {problems}"})
                return self._finish(session, SAFE_FALLBACK, trace)
            trace.append({"type": "guardrail", "name": "grounding_check", "status": "pass"})
            return self._finish(session, reply or SAFE_FALLBACK, trace)

        trace.append({"type": "guardrail", "name": "max_steps", "status": "fallback",
                      "detail": f"Hit {MAX_STEPS} tool steps without an answer."})
        return self._finish(session, SAFE_FALLBACK, trace)

    # ------------------------------------------------------------------ clarify-first rule
    def ambiguous_order_question(self, session: Session, text: str) -> list[dict] | None:
        """Open orders to ask about, or None when the message is specific enough (or not about status)."""
        if not session.signed_in or not session.customer:
            return None
        if not (STATUS_Q.search(text) and ORDER_WORD.search(text)) or ALL_ORDERS.search(text):
            return None
        open_orders = [o for o in self.toolbox.db.orders_for(session.customer.customer_id)
                       if o["status"] in OPEN_STATUSES]
        if len(open_orders) < 2:
            return None
        words = set(re.findall(r"[a-z0-9]+", text.lower()))
        if any(words & _order_hints(o) for o in open_orders):
            return None                     # they said which one (title, recipient, carrier, "gift"...)
        return open_orders

    @staticmethod
    def asks_which(reply: str, orders: list[dict]) -> bool:
        low = reply.lower()
        named = sum(1 for o in orders if any(i["title"].lower() in low for i in o["items"]))
        return "?" in reply and named >= 2 and "tracking number" not in low

    def clarifying_question(self, orders: list[dict]) -> str:
        ordered = sorted(orders, key=lambda o: o["status"] != "shipped")      # shipped first reads naturally
        parts = [_describe(o) for o in ordered]
        listed = ", ".join(parts[:-1]) + ", and " + parts[-1]
        return f"Happy to check! You have {len(orders)} open orders: {listed}. Which one do you mean?"

    def decide(self, session: Session, confirmation_id: str, action: str) -> dict[str, Any]:
        """The confirmation card's Confirm/Cancel buttons. No LLM involved: the click IS the consent.

        The exchange is still written to the transcript so the model knows what happened next turn.
        """
        trace: list[dict] = []
        if action == "cancel":
            result = self.toolbox.cancel_return(session, confirmation_id)
            trace.append({"type": "tool_call", "name": "cancel_return (button)", "input": {"confirmation_id": confirmation_id}})
            trace.append({"type": "tool_result", "name": "cancel_return", "output": result, "blocked": False})
            reply = ("No problem, I've cancelled that return. Nothing was submitted."
                     if "error" not in result else "That preview was already closed, so nothing changed.")
            note = "(Customer clicked Cancel on the return card.)"
        else:
            result = self.toolbox.confirm_return(session, confirmation_id, via_button=True)
            trace.append({"type": "tool_call", "name": "confirm_return (button)", "input": {"confirmation_id": confirmation_id}})
            trace.append({"type": "tool_result", "name": "confirm_return", "output": result, "blocked": False})
            if "error" in result:
                reply = ("That preview expired, so nothing was submitted. Ask me to check the return again and "
                         "I'll show current details." if "expired" in result["error"] else
                         "That preview is no longer active, so nothing was submitted. Ask me to check the return again.")
            elif result["status"] == "already_requested" or result.get("note"):
                reply = f"That return is already in, reference {result['rma_number']}. Nothing new was submitted."
            else:
                reply = (f"Done. Your return is submitted, reference {result['rma_number']}. A prepaid label was "
                         f"emailed to {result['label_emailed_to']}, and your refund of ${result['refund_amount']:.2f} "
                         f"goes back to your {result['refund_to']}. {result['refund_timeline']}")
            note = "(Customer clicked Confirm on the return card.)"
        session.messages.append({"role": "user", "content": note})
        return self._finish(session, reply, trace)

    # ------------------------------------------------------------------ guardrails
    @staticmethod
    def ungrounded_claims(session: Session, reply: str) -> list[str]:
        """Every $ amount and order number in the reply must appear in a tool result or customer message.

        Cheap, deterministic hallucination check aimed at the two things that hurt most in support:
        made-up money and made-up orders.
        """
        evidence = session.profile + " " + " ".join(
            m["content"] for m in session.messages if m["role"] in ("tool", "user") and m.get("content")
        )
        known_nums = {round(float(n), 2) for n in NUM_RE.findall(evidence.replace(",", ""))}
        known_ids = {i.upper() for i in ORDER_ID_RE.findall(evidence)}
        bad = []
        for amt in MONEY_RE.findall(reply):
            if round(float(amt.replace(",", "")), 2) not in known_nums:
                bad.append("$" + amt)
        for oid in ORDER_ID_RE.findall(reply):
            if oid.upper() not in known_ids:
                bad.append(oid)
        return bad

    def status_contradictions(self, session: Session, reply: str) -> list[str]:
        """Catch a reply that says an order has shipped/arrived when the order system says otherwise.

        Wrong delivery news is the other costly hallucination (after money): it sets false
        expectations. Checked sentence by sentence against live order data.
        """
        orders = []
        if session.signed_in:
            orders = self.toolbox.db.orders_for(session.customer.customer_id)
        else:
            orders = [o for o in (self.toolbox.db.get_order(i) for i in session.case.verified_order_ids) if o]
        problems = []
        shipped_re = re.compile(r"on (its|their|the) way|has shipped|have shipped|\bshipped\b|in transit|out for delivery|"
                                r"was delivered|were delivered|has arrived|have arrived|\barrived\b")
        negated_re = re.compile(r"(not|n't|never|before it|once it|will)\s*(yet\s*)?$")
        for sent in re.split(r"(?<=[.!?])\s+", reply):
            low = sent.lower()
            # every mention of an order in this sentence: (position, order)
            mentions = sorted((m.start(), o) for o in orders
                              for t in [i["title"].lower() for i in o["items"]] + [o["order_id"].lower()]
                              for m in re.finditer(re.escape(t), low))
            if not mentions:
                continue
            for m in shipped_re.finditer(low):
                before = [(pos, o) for pos, o in mentions if pos < m.start()]
                if not before:
                    continue
                o = before[-1][1]  # the status phrase belongs to the nearest order mentioned before it
                if negated_re.search(low[max(0, m.start() - 12):m.start()]):
                    continue
                phrase = m.group(0)
                if o["status"] == "processing":
                    problems.append(f"says {o['order_id']} {phrase}, but it is still processing (not shipped)")
                elif o["status"] == "shipped" and re.search(r"delivered|arrived", phrase) and \
                        not re.search(r"(should|will|expected to|estimated to|to be)\s*$", low[max(0, m.start() - 20):m.start()]):
                    problems.append(f"says {o['order_id']} {phrase}, but it is still in transit")
        return sorted(set(problems))

    # ------------------------------------------------------------------ internals
    def _call_llm(self, system: str, session: Session, ctx: dict, trace: list) -> AssistantTurn | None:
        t0 = time.time()
        try:
            turn = self.provider.complete(system, session.messages, self.toolbox.specs(), context=ctx)
        except Exception as e:  # network, auth, rate limit...
            trace.append({"type": "error", "name": "llm_call", "detail": f"{type(e).__name__}: {e}"[:300]})
            return None
        trace.append({"type": "llm_call", "model": f"{self.provider.name}/{self.provider.model}",
                      "ms": int((time.time() - t0) * 1000), "usage": turn.usage,
                      "decision": "tool_use" if turn.tool_calls else "reply"})
        return turn

    @staticmethod
    def _finish(session: Session, reply: str, trace: list) -> dict[str, Any]:
        session.messages.append({"role": "assistant", "content": reply})
        return {"reply": reply, "trace": trace}
