"""Tools the agent can call.

Design rule: **business policy lives here, in code, not in the prompt.**
The LLM chooses *which* tool to call and *how to talk about the result*.
The tools decide what is true (order data) and what is allowed (identity,
eligibility, refund math, confirm-before-act). If the model hallucinates or is
prompt-injected, the worst it can do is call a tool that says no.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

from .kb import HelpCenter
from .memory import Session
from .store import OrderDB
from .titles import match_titles

RETURN_WINDOW_DAYS = 30
DAMAGED_WINDOW_DAYS = 60
EBOOK_WINDOW_DAYS = 7
LABEL_FEE = 4.99
DAMAGE_REASONS = {"damaged", "defective", "wrong_item"}
CONFIRMATION_TTL_SECONDS = 10 * 60
REFUND_TIMELINE = ("Refund issued within 2 business days of the carrier scanning the package; "
                   "banks can take 3 to 5 business days to show it.")


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., dict]


class ToolError(Exception):
    pass


class Toolbox:
    def __init__(self, db: OrderDB | None = None, kb: HelpCenter | None = None, clock=time.time) -> None:
        self.db = db or OrderDB()
        self.kb = kb or HelpCenter()
        self.clock = clock
        self.tools: dict[str, Tool] = {}
        self._register()

    def specs(self) -> list[Tool]:
        return list(self.tools.values())

    def run(self, session: Session, name: str, args: dict) -> dict:
        tool = self.tools.get(name)
        if not tool:
            return {"error": f"Unknown tool '{name}'."}
        try:
            return tool.fn(session, **(args or {}))
        except TypeError as e:  # bad or missing args from the model
            return {"error": f"Invalid arguments for {name}: {e}"}
        except ToolError as e:
            return {"error": str(e)}

    # ---------------------------------------------------------------- helpers
    def _authorized_order(self, s: Session, order_id: str) -> dict:
        """Code-enforced access check: never trust the model to verify identity."""
        oid = (order_id or "").strip().upper()
        if oid not in s.case.verified_order_ids:
            raise ToolError("Order not verified in this conversation. Call get_order_details first "
                            "(guests must provide the order number and checkout email).")
        return self.db.get_order(oid)

    @staticmethod
    def _public_order(o: dict) -> dict:
        keys = ["order_id", "status", "placed_date", "delivered_date", "estimated_delivery",
                "carrier", "tracking_number", "last_scan", "payment_method", "ship_to", "gift_note"]
        out = {k: o[k] for k in keys if k in o}
        out["items"] = []
        for i in o["items"]:
            item = {k: i[k] for k in ("item_id", "title", "format", "price", "qty")}
            if i.get("return_rma"):
                item["return_already_requested"] = i["return_rma"]
            out["items"].append(item)
        out["order_total"] = round(sum(i["price"] * i["qty"] for i in o["items"]), 2)
        return out

    def _with_outlook(self, out: dict) -> dict:
        """Say plainly whether an undelivered order is on time, so the model never guesses 'delayed'."""
        eta = out.get("estimated_delivery")
        if out.get("status") in ("shipped", "processing") and eta:
            late = (self.db.today - date.fromisoformat(eta)).days
            out["delivery_outlook"] = (f"LATE by {late} days" if late > 0 else
                                       "on schedule (not late; do not call it delayed)")
        return out

    @staticmethod
    def _summary(o: dict) -> dict:
        return {"order_id": o["order_id"], "placed_date": o["placed_date"], "status": o["status"],
                "carrier": o.get("carrier"), "titles": [i["title"] for i in o["items"]],
                "formats": sorted({i["format"] for i in o["items"]}), "ship_to": o.get("ship_to")}

    def card_for(self, s: Session) -> dict | None:
        """The active return preview, shaped for the UI's one-click confirmation card."""
        now = self.clock()
        for cid, p in s.case.pending_returns.items():
            if p["expires_at"] > now:
                return {"confirmation_id": cid, "order_id": p["order_id"],
                        "items": [i["title"] for i in p["items"]], "subtotal": p["subtotal"],
                        "label_fee": p["label_fee"], "refund_amount": p["refund_amount"],
                        "refund_to": p["refund_to"], "expires_in_seconds": int(p["expires_at"] - now)}
        return None

    def customer_profile(self, s: Session) -> str | None:
        """What a good human agent sees on screen when a signed-in customer starts a chat.

        Built fresh from the order system every turn and placed in the system prompt, so the
        agent knows which book the customer means without interrogating them. Listing a
        signed-in customer's own orders also verifies them for this conversation.
        """
        if not s.signed_in:
            return None
        c = s.customer
        lines = [f"Name: {c.name} (call them {c.first_name}). Email: {c.email}. Member since {c.member_since}.",
                 f"Default shipping address: {c.address}."]
        if c.favorite_genres:
            lines.append(f"Usually buys: {c.favorite_genres}.")
        lines.append("Orders, newest first:")
        today = self.db.today
        for o in self.db.orders_for(c.customer_id):
            s.case.verified_order_ids.add(o["order_id"])
            items = "; ".join(
                f"{i['item_id']} {i['title']} ({i['format']}, ${i['price']:.2f})"
                + (f" [return {i['return_rma']} already requested]" if i.get("return_rma") else "")
                for i in o["items"])
            if o["status"] == "delivered":
                days = (today - date.fromisoformat(o["delivered_date"])).days
                state = f"delivered {o['delivered_date']} ({days} days ago)"
            elif o["status"] == "shipped":
                late = (today - date.fromisoformat(o["estimated_delivery"])).days
                state = (f"SHIPPED via {o.get('carrier')}, estimated delivery {o.get('estimated_delivery')} "
                         + (f"(LATE by {late} days)" if late > 0 else "(on schedule)")
                         + f"; latest scan: {o.get('last_scan', 'in transit')}; tracking number {o.get('tracking_number')}")
            else:
                state = (f"{o['status'].upper()}: NOT shipped yet, still being packed in the warehouse; "
                         f"estimated delivery {o.get('estimated_delivery')}")
            ship = o.get("ship_to") or c.address
            gift = f" GIFT with note \"{o['gift_note']}\"." if o.get("gift_note") else ""
            lines.append(f"- {o['order_id']} placed {o['placed_date']}: {state}. Ships to {ship}.{gift} Items: {items}")
        return "\n".join(lines)

    # ---------------------------------------------------------------- registry
    def _register(self) -> None:
        def add(name, description, props, required, fn):
            self.tools[name] = Tool(name, description, {"type": "object", "properties": props,
                                                        "required": required, "additionalProperties": False}, fn)

        add("find_orders",
            "Signed-in customers only. Find their orders by book title, the way the customer said it "
            "(typos and wrong word order are fine). Returns matching orders, OR a title_suggestion that you "
            "must confirm with the customer ('Did you mean ...?') before using it.",
            {"title": {"type": "string", "description": "The title as the customer said it"}},
            ["title"], self.find_orders)

        add("get_my_orders",
            "Signed-in customers only. List their recent orders (number, date, status, titles). Use it when "
            "they haven't given an order number or a title.",
            {}, [], self.get_my_orders)

        add("get_order_details",
            "Live status, items, tracking and dates for one order. Signed-in customers: order_id only. "
            "Guests: order_id AND the checkout email are both required.",
            {"order_id": {"type": "string", "description": "Order number, e.g. BK-10421"},
             "email": {"type": "string", "description": "Checkout email (required for guests)"}},
            ["order_id"], self.get_order_details)

        add("start_return",
            "Check return eligibility and calculate the refund for items in a verified order. Submits NOTHING: "
            "it returns a preview that the customer sees as a card with Confirm and Cancel buttons. Summarize "
            "it and ask them to confirm. Replaces any earlier preview.",
            {"order_id": {"type": "string"},
             "item_ids": {"type": "array", "items": {"type": "string"},
                          "description": "item_id values from get_order_details"},
             "reason": {"type": "string",
                        "enum": ["changed_mind", "damaged", "defective", "wrong_item", "no_longer_needed", "other"]}},
            ["order_id", "item_ids", "reason"], self.start_return)

        add("confirm_return",
            "Submit a previewed return after the customer clearly said yes in a NEW message (for example by "
            "voice). Customers can also confirm with the card's button, which does not need you.",
            {"confirmation_id": {"type": "string"}}, ["confirmation_id"], self.confirm_return)

        add("search_help_center",
            "Search Bookly's help center (shipping, returns policy, payments, account, gift cards). "
            "Must be called before answering any policy question.",
            {"query": {"type": "string"}}, ["query"], self.search_help_center)

        add("send_password_reset", "Email a password reset link to the given address.",
            {"email": {"type": "string"}}, ["email"], self.send_password_reset)

        add("escalate_to_human", "Hand the conversation to a human support agent with a summary.",
            {"reason": {"type": "string", "enum": ["customer_request", "lost_package", "dispute",
                                                   "out_of_scope", "upset_customer", "agent_stuck"]},
             "summary": {"type": "string", "description": "2-3 sentences for the human agent"}},
            ["reason", "summary"], self.escalate_to_human)

    # ---------------------------------------------------------------- order lookups
    def find_orders(self, s: Session, title: str) -> dict:
        if not s.signed_in:
            return {"error": "Customer is not signed in. Ask for the order number and checkout email instead."}
        orders = self.db.orders_for(s.customer.customer_id)
        found, suggestion = match_titles(title, [i["title"] for o in orders for i in o["items"]])
        if found:
            hits = [o for o in orders if any(i["title"] in found for i in o["items"])]
            for o in hits:
                s.case.verified_order_ids.add(o["order_id"])
            return {"status": "found", "matched_titles": found, "orders": [self._summary(o) for o in hits],
                    "note": "More than one order matches: ask which one." if len(hits) > 1 else None}
        if suggestion:
            return {"status": "title_suggestion", "title": suggestion,
                    "next_step": f"Ask exactly one question: 'Did you mean {suggestion}?' Do not look up the order "
                                 "until the customer confirms."}
        return {"status": "not_found", "next_step": "Ask for the order number, or call get_my_orders and let them pick."}

    def get_my_orders(self, s: Session) -> dict:
        if not s.signed_in:
            return {"error": "Customer is not signed in. Ask for the order number and checkout email instead."}
        orders = self.db.orders_for(s.customer.customer_id)
        for o in orders:  # listing your own orders while signed in verifies them
            s.case.verified_order_ids.add(o["order_id"])
        return {"orders": [self._summary(o) for o in orders]}

    def get_order_details(self, s: Session, order_id: str, email: str | None = None) -> dict:
        oid = (order_id or "").strip().upper()
        if oid.isdigit():
            oid = "BK-" + oid
        o = self.db.get_order(oid)
        not_found = {"error": "No order found matching that order number"
                              + ("" if s.signed_in else " and email") + ". Ask the customer to double-check."}
        if not o:
            return not_found
        if s.signed_in:
            if o["customer_id"] != s.customer.customer_id:
                return not_found  # same message: never reveal that someone else's order exists
        else:
            if not email:
                return {"error": "Guest customer: the checkout email is required. Ask for it."}
            if self.db.customers[o["customer_id"]].email != email.strip().lower():
                return not_found
        s.case.verified_order_ids.add(oid)
        return self._with_outlook(self._public_order(o))

    # ---------------------------------------------------------------- returns
    def start_return(self, s: Session, order_id: str, item_ids: list[str], reason: str) -> dict:
        o = self._authorized_order(s, order_id)
        today = self.db.today
        eligible, ineligible = [], []
        by_id = {i["item_id"]: i for i in o["items"]}
        for iid in dict.fromkeys(item_ids):
            item = by_id.get(iid)
            if not item:
                ineligible.append({"item_id": iid, "reason": "Item not found in this order."})
                continue
            why = None
            if item.get("return_rma"):
                why = f"A return was already requested for this item ({item['return_rma']})."
            elif o["status"] != "delivered":
                why = (f"Order is still {o['status']}, so there is nothing to return yet. "
                       + ("A human agent can still cancel it." if o["status"] == "processing"
                          else "It can be returned once it is delivered."))
            elif item["format"] in ("ebook", "audiobook"):
                if item.get("downloaded"):
                    why = "Digital titles that have been downloaded are not refundable."
                elif (today - date.fromisoformat(o["placed_date"])).days > EBOOK_WINDOW_DAYS:
                    why = f"Digital titles can only be refunded within {EBOOK_WINDOW_DAYS} days of purchase."
            else:
                days = (today - date.fromisoformat(o["delivered_date"])).days
                window = DAMAGED_WINDOW_DAYS if reason in DAMAGE_REASONS else RETURN_WINDOW_DAYS
                if days > window:
                    why = f"Delivered {days} days ago; the return window for this reason is {window} days."
            if why:
                ineligible.append({"item_id": iid, "title": item["title"], "reason": why})
            else:
                eligible.append({"item_id": iid, "title": item["title"],
                                 "price": round(item["price"] * item["qty"], 2),
                                 "digital": item["format"] in ("ebook", "audiobook")})

        result: dict[str, Any] = {"order_id": o["order_id"], "eligible_items": eligible,
                                  "ineligible_items": ineligible}
        if not eligible:
            result["can_return"] = False
            return result

        subtotal = round(sum(i["price"] for i in eligible), 2)
        needs_label = any(not i["digital"] for i in eligible)
        fee = LABEL_FEE if (needs_label and reason not in DAMAGE_REASONS) else 0.0
        refund = round(subtotal - fee, 2)
        # Spread the fee over items so each stored return row carries its own refund.
        items = [{**i, "refund": i["price"]} for i in eligible]
        if fee:
            items[0]["refund"] = round(items[0]["refund"] - fee, 2)
        cid = "RC-" + secrets.token_hex(3).upper()
        s.case.pending_returns.clear()  # one live preview at a time: a correction replaces the old one
        s.case.pending_returns[cid] = {
            "order_id": o["order_id"], "items": items, "reason": reason, "subtotal": subtotal,
            "label_fee": fee, "refund_amount": refund, "refund_to": o["payment_method"],
            "issued_turn": s.turn, "expires_at": self.clock() + CONFIRMATION_TTL_SECONDS,
        }
        result.update({
            "can_return": True, "confirmation_id": cid, "items_subtotal": subtotal, "label_fee": fee,
            "refund_amount": refund, "refund_to": o["payment_method"],
            "replacement_option": ("Because the item arrived damaged/defective/wrong, the customer may choose a "
                                   "free replacement INSTEAD of this refund (not both). Mention it as an either/or."
                                   if reason in DAMAGE_REASONS else None),
            "expires_in_minutes": CONFIRMATION_TTL_SECONDS // 60,
            "next_step": "The customer now sees a card with Confirm and Cancel buttons. Summarize the preview "
                         "in one or two sentences and ask them to confirm. Do not call confirm_return now.",
        })
        return result

    def confirm_return(self, s: Session, confirmation_id: str, via_button: bool = False) -> dict:
        cid = (confirmation_id or "").strip().upper()
        if cid in s.case.completed_by_confirmation:  # double click or retry: same answer, nothing new
            return {**s.case.completed_by_confirmation[cid], "note": "Already submitted."}
        pending = s.case.pending_returns.get(cid)
        if not pending:
            return {"error": "That preview is no longer active (it was replaced or cancelled). Call start_return again."}
        if pending["expires_at"] <= self.clock():
            del s.case.pending_returns[cid]
            return {"error": "That preview expired. Call start_return again so the customer sees current details."}
        # Guardrail: a model-initiated confirm needs a customer message AFTER the preview.
        # A button click is the customer's own action, so it doesn't.
        if not via_button and pending["issued_turn"] >= s.turn:
            return {"error": "BLOCKED: the customer has not replied to the return preview yet. "
                             "Wait for them to confirm."}
        order = self.db.get_order(pending["order_id"])
        # The database enforces one return per item, so a return created elsewhere since the
        # preview (another tab, a retry) comes back as the existing RMA instead of a duplicate.
        rma, created = self.db.create_return(order["order_id"], pending["items"], pending["reason"])
        email = s.customer.email if s.customer else self.db.customers[order["customer_id"]].email
        if created:
            self.db.send_email(email, f"Your Bookly return label ({rma})")
        del s.case.pending_returns[cid]
        done = {"status": "submitted" if created else "already_requested", "rma_number": rma,
                "order_id": order["order_id"], "items": [i["title"] for i in pending["items"]],
                "refund_amount": pending["refund_amount"], "refund_to": pending["refund_to"],
                "label_emailed_to": email, "refund_timeline": REFUND_TIMELINE}
        s.case.completed_by_confirmation[cid] = done
        s.case.completed_returns.append(done)
        return done

    def cancel_return(self, s: Session, confirmation_id: str) -> dict:
        cid = (confirmation_id or "").strip().upper()
        if s.case.pending_returns.pop(cid, None) is None:
            return {"error": "That preview is no longer active."}
        return {"status": "cancelled"}

    # ---------------------------------------------------------------- everything else
    def search_help_center(self, s: Session, query: str) -> dict:
        hits = self.kb.search(query, k=3)
        if not hits:
            return {"results": [], "note": "No matching articles. Do not guess; offer a human agent."}
        return {"results": hits}

    def send_password_reset(self, s: Session, email: str) -> dict:
        if s.signed_in:
            email = s.customer.email  # signed in: only ever send to the account's own email
        if self.db.customer_by_email(email):
            self.db.send_email(email.strip().lower(), "Reset your Bookly password")
        # Identical response either way: prevents account enumeration.
        return {"message": "If an account exists for that email, a reset link has been sent. "
                           "It expires in 30 minutes. Check spam if it doesn't arrive."}

    def escalate_to_human(self, s: Session, reason: str, summary: str) -> dict:
        if s.case.escalation_ticket:
            return {"ticket_id": s.case.escalation_ticket, "note": "Already escalated."}
        tid = self.db.add_ticket(s.customer.email if s.customer else "guest", reason, summary)
        s.case.escalation_ticket = tid
        return {"ticket_id": tid, "expected_response": "A Bookly support specialist will reply by email within 4 hours.",
                "transcript_attached": True}
