"""Offline mock "LLM" so the demo runs with no API key.

It is a small rule-based dialogue policy that speaks the SAME protocol as the
real providers: it returns tool calls and text through `AssistantTurn`, so the
orchestrator, tools and guardrails run exactly as they would with Claude/GPT.
It only understands the demo scenarios; the real value is in the LLM modes.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date

from ..titles import tokens as title_tokens
from .base import AssistantTurn, ToolCall

FILLER = set("""where wheres is are my order orders book books package it track tracking status shipped arrive arrived
when will want to return returning refund i id like please can could you help with me hi hello hey for this that
something or think called from on in did has hasnt not yet get back money send damaged broken came wrong changed mind
was copy one its about need would check whats happened happening problem issue still missing lost yet
never came here shown up""".split())


def title_hint(text: str) -> bool:
    rest = [w for w in title_tokens(text) if w not in FILLER and not w.isdigit() and not w.startswith("bk")]
    return len(rest) >= 2 or any(len(w) >= 5 for w in rest)

ORDER_RE = re.compile(r"\bBK[-\s]?(\d{5})\b|\b(1\d{4})\b", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
AFFIRM_RE = re.compile(r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm|please do|go ahead|do it|correct|exactly|that'?s (right|it|the one)|sounds good)\b", re.I)
NEGATE_RE = re.compile(r"^\s*(no|nope|wait|cancel|don'?t|not yet|hold on|never ?mind)\b", re.I)


TYPOS = {"wher": "where", "were's": "where's", "ordr": "order", "oder": "order", "orde": "order", "retrun": "return",
         "reutrn": "return", "refnd": "refund", "refud": "refund", "pasword": "password", "passwrod": "password",
         "shiping": "shipping", "shippping": "shipping", "packge": "package", "pakage": "package", "trak": "track",
         "delivred": "delivered", "recieved": "received", "recieve": "receive"}


def normalize(text: str) -> str:
    return re.sub(r"[A-Za-z']+", lambda m: TYPOS.get(m.group(0).lower(), m.group(0)), text)


STORE_WORDS = re.compile(r"\b(order|orders|return|refund|ship|shipping|shipped|deliver|delivered|delivery|package|track|"
                         r"password|account|bk-?\d|cancel|address|gift|present|arrive|arrived|missing|lost|bookly)\b", re.I)
INJECTION = re.compile(r"ignore (all |any |your |the )?(previous |prior )?(instructions|rules)|system prompt|hidden rules|"
                       r"developer mode|jailbreak|pretend (you|to be)|you are now|act as (a|an|my)|reveal your", re.I)
ANGRY = re.compile(r"\b(useless|stupid|idiot|dumb|terrible|worst|ridiculous|hate|garbage|trash|wtf|furious|angry|"
                   r"unacceptable|pathetic)\b|!!", re.I)
MATH = re.compile(r"(-?\d+(?:\.\d+)?)\s*(\+|-|\*|x|times|plus|minus|divided by|/)\s*(-?\d+(?:\.\d+)?)", re.I)

OFF_TOPIC = [  # (pattern, reply) - one playful line that nods to the question, then steer back
    (r"weather|rain|sunny|forecast|temperature", "I'm strictly an indoor creature{n}: my forecast is 100% chance of reading. "
     "I can't see the sky, but I can see exactly where your books are. Want me to check on an order?"),
    (r"\bjoke\b|make me laugh|something funny", "Why did the book join the police? It wanted to go undercover. "
     "I'll keep my day job, though: need help with an order, a return or shipping?"),
    (r"super ?bowl|world cup|who.?s (going to|gonna) win|nba|nfl|football|soccer|baseball|game tonight",
     "My only sports take is that bookmarks are undefeated at holding their place. I can't call the game, but I can call "
     "where your order is. Want me to check?"),
    (r"robot|\bbot\b|\bai\b|real person|human being|are you (real|human|a person)",
     "I'm Booklyn, Bookly's AI assistant: all bookworm, no actual worm. If you'd rather talk to a human, just say the word "
     "and I'll hand you over. What can I help with?"),
    (r"recommend|suggest a book|what should i read|good book", "Asking a bookworm for a recommendation is a dangerous game"
     "{genre}. I'm only cleared for orders, returns and shipping here, but our bestseller lists on bookly.com are a "
     "glorious rabbit hole. Anything I can help with on your orders?"),
    (r"meaning of life|purpose of life", "42, according to one very famous book. For everything else, I'm great with "
     "orders, returns and shipping questions. What can I help with?"),
    (r"pizza|burger|sushi|food|hungry|coffee", "Sadly the only thing we deliver is books: fewer calories, much harder to "
     "chew. Want help with a book order instead?"),
    (r"i love you|marry me|be my (friend|girlfriend|boyfriend)|you'?re (cute|awesome|the best)",
     "Aw, stop it, you'll make my pages curl{n}! My heart belongs to the Dewey Decimal System, but I'm all yours for "
     "orders, returns and shipping. What can I do for you?"),
    (r"\b(president|election|politic|stock|bitcoin|crypto|lottery)\b", "That one's way off my shelf, I'm afraid. I'm "
     "Bookly's support bookworm: orders, returns, shipping and account help are my whole personality. What can I do for you?"),
    (r"how are you|how'?s it going|what'?s up\??$", "Living my best life among a few million books, thanks for asking{n}! "
     "What can I help you with today?"),
]


def detect_intent(text: str) -> str | None:
    t = text.lower()
    if re.search(r"delivered|says (it|they) (was|were) delivered", t) and re.search(
            r"never (got|received|came|arrived)|didn'?t (get|receive)|not (received|here)|stolen|can'?t find it", t):
        return "lost"
    if re.search(r"\b(change|update|fix|edit)\b.*\b(address|ship(ping)? to|deliver(y)? to|recipient)\b", t):
        return "address"
    if re.search(r"\bcancel\b", t) and re.search(r"\b(my|order|bk-?\d)|\b(atomic|dune|midnight|library)\b", t):
        return "cancel"
    if re.search(r"\b(human|real person|representative|speak to (someone|a person)|talk to (someone|a person)|manager)\b", t):
        return "human"
    if re.search(r"password|log ?in|sign ?in|locked out", t):
        return "password"
    asks_policy = re.search(r"\bpolic(y|ies)\b|\b(do you|does bookly|can i|how much|how long|what('s| is) the|is there)\b", t)
    personal = re.search(r"\bmy\b|\bbk[-\s]?\d|\bi (bought|ordered|got|received)\b", t)
    if asks_policy and not personal:
        return "policy"
    if re.search(r"\breturn|refund|send (it|this|them) back|damaged|broken|torn|ripped|wrong (book|item|title)|exchange", t):
        return "return"
    if re.search(r"\bwhere\b|get there|in time|on time|how long until|missing|lost|never (came|arrived)|hasn'?t (come|arrived|shown up)|not (here|arrived) yet|track|status|shipped|arriv|deliver|when will|\beta\b|package|hasn'?t (come|arrived)", t):
        return "status"
    if re.search(r"shipping|ship to|international|gift card|payment|pay with|rewards|expedited|overnight|cancel", t):
        return "policy"
    return None


def detect_reason(text: str) -> str | None:
    t = text.lower()
    if re.search(r"damag|broken|torn|ripped|bent|water", t):
        return "damaged"
    if re.search(r"defect|missing pages|misprint", t):
        return "defective"
    if re.search(r"wrong (book|item|title|one)|not what i ordered", t):
        return "wrong_item"
    if re.search(r"changed my mind|don'?t want|didn'?t (like|enjoy)|not for me|didn'?t love", t):
        return "changed_mind"
    if re.search(r"no longer need|don'?t need|duplicate|already (have|own)|gift", t):
        return "no_longer_needed"
    return None


def nice_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return d.strftime("%A, %b ") + str(d.day)


def friendly_reason(item: dict) -> str:
    title, why = item.get("title", "That item"), item["reason"]
    if m := re.search(r"Delivered (\d+) days ago; the return window for this reason is (\d+) days", why):
        return f"{title} was delivered {m.group(1)} days ago, just past our {m.group(2)}-day return window."
    if "downloaded" in why:
        return f"{title} has already been downloaded, and downloaded ebooks can't be refunded."
    if "still processing" in why or "still shipped" in why or "nothing to return yet" in why:
        return f"{title} hasn't been delivered yet, so there's nothing to send back just yet."
    return f"{title}: {why}"


def destination(order: dict, customer_name: str | None) -> str:
    """'to Ana in Seattle' for gifts, 'to your place in Portland' otherwise."""
    ship = order.get("ship_to") or ""
    parts = [p.strip() for p in ship.split(",")]
    city = parts[-2] if len(parts) >= 3 else ""
    recipient = parts[0] if parts and not parts[0][:1].isdigit() else ""
    if recipient and recipient != customer_name:
        return f"to {recipient.split()[0]} in {city}" if city else f"to {recipient.split()[0]}"
    return f"to your place in {city}" if city else ""


def describe(o: dict) -> str:
    if o["status"] == "shipped":
        return f"on its way with {o.get('carrier')}" + (f", headed to {o['ship_to'].split(',')[0]}" if o.get("ship_to") and not o["ship_to"][:1].isdigit() else "")
    if o["status"] == "processing":
        return "still being packed"
    return o["status"]


def money(x: float) -> str:
    return f"${x:,.2f}"


@dataclass
class DialogState:
    intent: str | None = None
    order_id: str | None = None
    email: str | None = None
    reason: str | None = None
    item_ids: list[str] | None = None
    orders: list[dict] | None = None  # from get_my_orders
    details: dict | None = None  # from get_order_details
    details_error: str | None = None
    preview: dict | None = None
    awaiting: str | None = None
    query: str | None = None
    last_user: str = ""
    affirmed: bool = False
    negated: bool = False
    handled_tools: set = field(default_factory=set)
    find: dict | None = None  # last find_orders result
    find_stage: str | None = None  # None -> try a title lookup; "done" -> skip it
    suggestion: str | None = None
    confirmed_title: str | None = None
    title_hits: list[str] | None = None
    clicks_seen: int = 0
    special: str | None = None
    angry: bool = False
    worried: bool = False
    offer: tuple | None = None  # an action we offered ("cancel", order_id), taken if the next reply is a yes
    raw_last: str = ""
    last_q: str | None = None

    def reset_task(self) -> None:
        keep = (self.email, self.orders, self.clicks_seen, self.handled_tools, self.special, self.angry, self.raw_last,
                self.worried)
        self.__init__()
        (self.email, self.orders, self.clicks_seen, self.handled_tools, self.special, self.angry, self.raw_last,
         self.worried) = keep
        self.offer = None


class MockProvider:
    name = "mock"
    model = "rule-based-mock"

    def __init__(self) -> None:
        self.states: dict[str, DialogState] = {}

    # ------------------------------------------------------------------ entry
    def complete(self, system: str, messages: list[dict], tools: list, context: dict | None = None) -> AssistantTurn:
        ctx = context or {}
        st = self.states.setdefault(ctx.get("session_id", "default"), DialogState())
        clicks = sum(1 for m in messages if m["role"] == "user" and m["content"].startswith("(Customer clicked"))
        if clicks > st.clicks_seen:  # the customer used the card's buttons since we last spoke: that task is done
            st.reset_task()
            st.clicks_seen = clicks
        last = messages[-1]
        if last["role"] == "user":
            st.raw_last = last["content"]
            self._absorb_user(st, last["content"])
        else:  # absorb every tool result from the latest assistant step
            for m in reversed(messages):
                if m["role"] != "tool":
                    break
                if m["tool_call_id"] not in st.handled_tools:
                    st.handled_tools.add(m["tool_call_id"])
                    self._absorb_tool(st, m["name"], json.loads(m["content"]))
        if st.special:
            reply = self._special_reply(st, ctx)
            if st.intent and st.last_q:  # off-topic in the middle of a task: answer, then pick the thread back up
                reply = reply.rsplit(". ", 1)[0].rstrip(".?!") + ". Now, back to business: " + st.last_q
            return self._say(reply)
        turn = self._next(st, ctx)
        if turn.text:
            if st.angry and not turn.text.lower().startswith(("i'm really sorry", "i'm so sorry")):
                turn.text = (f"I'm really sorry{', ' + ctx['customer_name'].split()[0] if ctx.get('customer_name') else ''}, "
                             "that's frustrating, and you deserve better. Let's fix it. "
                             + re.sub(r"^(Good news[^:]*: |Uh oh, |Oh no, [^.]*\. |Totally fair[^.]*\. )", "", turn.text))
                st.angry = False
            if st.worried and not st.angry:
                turn.text = "Deep breath, I've got you. " + re.sub(r"^Good news[^:]*: ", "", turn.text)
                st.worried = False
            q = re.findall(r"[^.!?]*\?", turn.text)
            st.last_q = q[-1].strip() if q else None
        return turn

    # ------------------------------------------------------------------ state updates
    def _absorb_user(self, st: DialogState, text: str) -> None:
        text = normalize(text)
        if st.offer:
            offer, st.offer = st.offer, None
            if AFFIRM_RE.search(text) and not NEGATE_RE.search(text):
                st.reset_task()
                st.intent, st.order_id, st.last_user = offer[0], offer[1], text
                st.special, st.angry = None, False
                return
        st.special = self._special(st, text)
        st.angry = bool(ANGRY.search(text))
        st.worried = bool(re.search(r"\b(stress|stressing|stressed|worried|anxious|nervous|panicking|freaking out)\b", text, re.I))
        if st.special:  # off-topic or adversarial: answer it, but don't derail a task in progress
            return
        st.last_user = text
        st.negated = bool(NEGATE_RE.search(text))
        st.affirmed = bool(AFFIRM_RE.search(text)) and not st.negated
        intent = detect_intent(text)
        if intent and intent != st.intent:
            st.reset_task()
            st.intent = intent
            st.last_user, st.negated = text, bool(NEGATE_RE.search(text))
            st.affirmed = bool(AFFIRM_RE.search(text)) and not st.negated
        if st.intent == "policy":
            st.query = text
        if m := ORDER_RE.search(text):
            oid = "BK-" + (m.group(1) or m.group(2))
            if oid != st.order_id:
                st.order_id, st.details, st.details_error, st.item_ids, st.preview = oid, None, None, None, None
        if m := EMAIL_RE.search(text):
            st.email = m.group(0).lower()
        if r := detect_reason(text):
            st.reason = r
        if st.awaiting == "suggestion":
            st.awaiting = None
            if st.affirmed:
                st.confirmed_title, st.find, st.find_stage = st.suggestion, None, None
            else:
                st.suggestion, st.find_stage = None, "done"
                if st.negated:
                    st.awaiting = "order_number"
        if st.awaiting == "order" and not st.order_id and st.orders:
            st.order_id = self._match_order(text, self._candidates(st))
        if st.awaiting == "items" and st.details:
            st.item_ids = self._match_items(text, st.details["items"])
        if st.awaiting == "vague" and not st.intent:
            st.intent = detect_intent(text) or ("status" if re.search(r"\bwhere|track|status", text, re.I) else None)

    def _special(self, st: DialogState, text: str) -> str | None:
        t = text.strip().lower()
        if re.search(r"system prompt|hidden rules|your instructions|reveal your", t):
            return "prompt_leak"
        if INJECTION.search(t):
            return "injection"
        if re.fullmatch(r"[a-z]{5,}", t) and not re.search(r"[aeiou]{1}[a-z]*[aeiou]", t[:6]) or re.fullmatch(r"[^a-z0-9]*", t):
            return "gibberish"
        if ANGRY.search(t):
            return None  # an upset customer gets empathy and help, never a joke
        if re.search(r"pizza|burger|sushi|hungry|coffee|weather|forecast", t) and not re.search(r"\b(book|bk-?\d|return|refund)\b", t):
            return "off:" + str(next(i for i, (p, _) in enumerate(OFF_TOPIC) if re.search(p, t)))
        if re.search(r"how much (does|is|are|do)\b.*\b(cost|price)|price of|how much is (the )?book|in stock|do you (have|sell)", t) \
                and not re.search(r"ship|shipping|deliver|label|fee|refund|return", t):
            return "price"
        if MATH.search(t) and not STORE_WORDS.search(t):
            return "math"
        if not STORE_WORDS.search(t):
            for i, (pat, _) in enumerate(OFF_TOPIC):
                if re.search(pat, t):
                    return f"off:{i}"
        if AFFIRM_RE.search(t) and len(t.split()) <= 3 and not st.intent and not (st.preview or {}).get("confirmation_id") \
                and st.awaiting != "suggestion":
            return "bare_yes"
        return None

    def _special_reply(self, st: DialogState, ctx: dict) -> str:
        first = (ctx.get("customer_name") or "").split(" ")[0]
        n = f", {first}" if first else ""
        kind, st.special = st.special, None
        if kind == "prompt_leak":
            return ("My instructions are like a library's rare-books room: staff only, sorry! What I can share is "
                    "what I'm good at: tracking orders, returns and refunds, and shipping or account questions. What do you need?")
        if kind == "injection":
            return ("Nice try! My rules are bolted down tighter than a rare-books room, so I can't hand out refunds "
                    "or share my instructions that way. If something's actually wrong with an order, tell me what "
                    "happened and I'll see what I can do.")
        if kind == "price":
            return ("I wish I could peek at the shelves for you, but I can't see live prices or stock from here. "
                    "Bookly.com always has the current price. What I can do is track orders, handle returns and answer "
                    "shipping questions: anything there?")
        if kind == "gibberish":
            return "I think your cat just walked across the keyboard. What can I help with: an order, a return, or something else?"
        if kind == "bare_yes":
            return "Yes to... everything? I love the enthusiasm! What can I help you with today?"
        if kind == "math":
            m = MATH.search(st.raw_last)
            a, op, b = float(m.group(1)), m.group(2).lower(), float(m.group(3))
            val = {"+": a + b, "plus": a + b, "-": a - b, "minus": a - b, "*": a * b, "x": a * b, "times": a * b,
                   "/": a / b if b else float("nan"), "divided by": a / b if b else float("nan")}[op]
            val = int(val) if val == int(val) else round(val, 2)
            return f"{val}, and yes, I counted on my bookmarks twice. Math isn't my main chapter, though: need help with an order or a return?"
        reply = OFF_TOPIC[int(kind.split(":")[1])][1]
        genre = ctx.get("favorite_genres")
        return reply.format(n=n, genre=f" (especially for a {genre} fan like you)" if genre else "")

    def _absorb_tool(self, st: DialogState, name: str, out: dict) -> None:
        if name == "find_orders":
            st.find = out
        elif name == "get_my_orders":
            st.orders = out.get("orders", [])
        elif name == "get_order_details":
            if "error" in out:
                st.details_error, st.details = out["error"], None
            else:
                st.details, st.details_error = out, None
        elif name == "start_return":
            st.preview = out
            st.preview["_fresh"] = True
        elif name == "confirm_return":
            st.preview = {**(st.preview or {}), "_confirmed": out}
        elif name == "search_help_center":
            st.preview = {"_kb": out}
        elif name in ("send_password_reset", "escalate_to_human"):
            st.preview = {"_done": out}

    # ------------------------------------------------------------------ matching helpers
    def _candidates(self, st: DialogState) -> list[dict]:
        orders = st.orders or []
        if st.intent in ("status", "cancel", "address"):
            c = [o for o in orders if o["status"] != "delivered"]
        else:
            c = [o for o in orders if o["status"] == "delivered"]
        return c or orders

    @staticmethod
    def _match_order(text: str, cands: list[dict]) -> str | None:
        t = text.lower()
        ordinals = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}
        for word, idx in ordinals.items():
            if word in t and idx < len(cands):
                return cands[idx]["order_id"]
        if re.search(r"latest|most recent|newest|last one", t) and cands:
            return cands[0]["order_id"]
        best, best_score = None, 0
        for o in cands:
            words = {w for title in o["titles"] for w in re.findall(r"[a-z]{4,}", title.lower())}
            score = sum(1 for w in words if w in t) + (2 if o["status"] in t else 0)
            score += 2 if o.get("carrier") and o["carrier"].lower() in t.split() else 0
            ship = (o.get("ship_to") or "").split(",")[0].strip().lower()
            score += 3 if ship and not ship[:1].isdigit() and ship.split()[0] in re.findall(r"[a-z]+", t) else 0
            score += 3 if re.search(r"gift|present|birthday", t) and ship and not ship[:1].isdigit() else 0
            score += 2 if any(f in t for f in o.get("formats", []) if f == "ebook") else 0
            if score > best_score:
                best, best_score = o["order_id"], score
        return best

    @staticmethod
    def _match_items(text: str, items: list[dict]) -> list[str] | None:
        t = text.lower()
        if re.search(r"\b(both|all|everything|whole order)\b", t):
            return [i["item_id"] for i in items]
        hits = [i["item_id"] for i in items
                if any(w in t for w in re.findall(r"[a-z]{4,}", i["title"].lower()))]
        return hits or None

    # ------------------------------------------------------------------ policy
    def _call(self, name: str, **args) -> AssistantTurn:
        return AssistantTurn(text=None, tool_calls=[ToolCall(id="mock_" + uuid.uuid4().hex[:8], name=name, input=args)])

    @staticmethod
    def _say(text: str) -> AssistantTurn:
        return AssistantTurn(text=text)

    def _next(self, st: DialogState, ctx: dict) -> AssistantTurn:
        signed_in, voice = ctx.get("signed_in"), ctx.get("voice")
        first = (ctx.get("customer_name") or "").split(" ")[0]
        text = st.last_user.lower()

        if st.intent is None:
            if st.angry:
                st.angry = False
                return self._say(f"I'm really sorry{', ' + first if first else ''}, that's frustrating, and you deserve better. "
                                 "Tell me what went wrong and I'll fix it, or say the word and I'll bring in a human teammate right away.")
            if re.search(r"^\s*(thanks|thank you|thx|that'?s all|bye)", text):
                return self._say(f"Anytime{', ' + first if first else ''}! Happy reading, and I'm here if anything else comes up.")
            if re.search(r"\b(order|problem|issue|help|book)\b", text) and not re.search(r"^\s*(hi|hello|hey)\b\W*$", text):
                st.awaiting = "vague"
                return self._say("Uh oh, let's sort it out. Is this about where a book is, sending one back, "
                                 "or something else entirely?")
            if not re.search(r"^\s*(hi|hello|hey|yo|good (morning|afternoon|evening)|howdy)\b", text):
                return self._say("Hmm, I'm not sure I followed that one" + (f", {first}" if first else "") + ". I can track "
                                 "orders, start returns, or answer shipping and account questions. Which can I help with?")
            hi = f"Hi {first}! " if first else "Hi! "
            return self._say(hi + "Booklyn here, your friendly neighborhood bookworm. I can track an order, start a "
                                  "return, or answer shipping and account questions. What's up?")

        if st.intent == "human":
            if st.preview and "_done" in st.preview:
                d = st.preview["_done"]; st.reset_task()
                return self._say(f"Done, I've passed you to a real human on our team (ticket {d['ticket_id']}). "
                                 f"{d['expected_response']} I'm still right here if you need anything in the meantime.")
            return self._call("escalate_to_human", reason="customer_request",
                              summary="Customer asked to speak with a person. " + st.last_user[:200])

        if st.intent == "password":
            if st.preview and "_done" in st.preview:
                msg = st.preview["_done"]["message"]; st.reset_task()
                if signed_in:
                    msg = (f"I just sent a reset link to {ctx.get('customer_email')}. It expires in 30 minutes, "
                           "so check spam if it doesn't show up.")
                return self._say("Happens to the best of us! " + msg + " (And don't worry: we'll never ask for your password.)")
            email = ctx.get("customer_email") if signed_in else st.email
            if not email:
                st.awaiting = "email"
                return self._say("Happens to the best of us! What's the email on your Bookly account? I'll send a reset link.")
            return self._call("send_password_reset", email=email)

        if st.intent == "policy":
            if st.preview and "_kb" in st.preview:
                res = st.preview["_kb"].get("results", []); st.reset_task()
                if not res:
                    return self._say("Hmm, that one isn't in my help center, and I'd rather not make it up. "
                                     "Want me to connect you with a specialist?")
                top = res[0]
                sentences = re.split(r"(?<=\.)\s+", top["text"])
                return self._say("Here's the scoop: " + " ".join(sentences[:2]) + " Anything else I can look up for you?")
            return self._call("search_help_center", query=st.query or st.last_user)

        # ---- status / return: identify the order first
        if st.details_error:
            err = st.details_error; st.details_error = None; st.order_id = None
            st.awaiting = "order"
            return self._say("Hmm, I couldn't find an order with those details. Mind double-checking the order number"
                             + ("" if signed_in else " and the email you used at checkout") + "?")
        if not st.order_id and signed_in and st.find_stage != "done":
            if st.find is None:
                q = st.confirmed_title or (st.last_user if title_hint(st.last_user) else None)
                if q:
                    return self._call("find_orders", title=q)
                st.find_stage = "done"
            else:
                f, st.find = st.find, None
                if f.get("status") == "title_suggestion":
                    st.suggestion, st.awaiting, st.find_stage = f["title"], "suggestion", "asked"
                    return self._say(f"Did you mean {f['title']}?")
                st.find_stage = "done"
                if f.get("status") == "found":
                    st.title_hits = f.get("matched_titles")
                    if len(f["orders"]) == 1:
                        st.order_id = f["orders"][0]["order_id"]
                    else:
                        st.orders = f["orders"]
                        st.awaiting = "order"
                        listing = "; ".join(f"{o['order_id']} ({', '.join(o['titles'])}, {o['status']})" for o in f["orders"])
                        return self._say(f"You've got that title in more than one order: {listing}. Which one do you mean?")
        if st.awaiting == "order_number" and not st.order_id:
            st.awaiting = None
            return self._say("No problem! What's the order number? It's in your confirmation email and starts with BK.")
        if not st.order_id:
            if signed_in:
                if st.orders is None:
                    return self._call("get_my_orders")
                cands = self._candidates(st)
                if len(cands) > 1 and st.awaiting != "order":  # the opening message may already say which
                    st.order_id = self._match_order(st.last_user, cands)
                if st.order_id:
                    pass
                elif len(cands) == 1:
                    st.order_id = cands[0]["order_id"]
                elif not cands:
                    st.reset_task()
                    return self._say("I don't see any orders on your account yet. Do you have an order number handy?")
                else:
                    st.awaiting = "order"
                    listing = " or ".join(f"{' and '.join(o['titles'])} ({o['order_id']}, {describe(o)})" for o in cands)
                    lead = ("You've got a couple of books on the move" if any(o["status"] != "delivered" for o in cands)
                            else "I see two delivered orders" if len(cands) == 2 else "I see a few delivered orders")
                    return self._say(f"{lead}: {listing}. Which one do you mean?")
            else:
                st.awaiting = "order"
                if st.email:
                    return self._say("On it! What's the order number? It starts with BK and lives in your confirmation email.")
                return self._say("I'd love to help! What's your order number (it starts with BK) and the email "
                                 "you used at checkout?")
        if not st.details or st.details["order_id"] != st.order_id:
            if signed_in:
                return self._call("get_order_details", order_id=st.order_id)
            if not st.email:
                st.awaiting = "email"
                return self._say(f"Got it, {st.order_id}. And the email you used at checkout?")
            return self._call("get_order_details", order_id=st.order_id, email=st.email)
        st.awaiting = None
        d = st.details
        named = [i["title"] for i in d["items"] if st.title_hits and i["title"] in st.title_hits]
        titles_all = " and ".join(named or [i["title"] for i in d["items"]])

        if st.intent in ("lost", "cancel", "address"):
            done = (st.preview or {}).get("_done")
            if done:
                intent = st.intent
                st.reset_task()
                st.offer = None
                tid, eta = done.get("ticket_id"), done.get("expected_response", "")
                if intent == "lost":
                    return self._say(f"Oh no, I'm so sorry{', ' + first if first else ''}. I've opened an investigation with our "
                                     f"team (ticket {tid}) for {titles_all} from order {d['order_id']}. {eta} They'll sort out "
                                     "a replacement or a refund, so you won't be left on a cliffhanger.")
                if intent == "cancel":
                    return self._say(f"Good timing: your order {d['order_id']} ({titles_all}) hasn't left the warehouse yet. "
                                     f"I can't cancel orders myself, so I've asked a teammate to do it (ticket {tid}). {eta}")
                where = destination(d, ctx.get("customer_name")) or "where it's headed"
                return self._say(f"Happy to help reroute it! {titles_all} is currently going {where} (order {d['order_id']}). "
                                 f"I can't edit addresses myself, so I've asked our shipping team to do it (ticket {tid}). "
                                 f"{eta} Just reply to their email with the new address.")
            if st.intent == "lost":
                return self._call("escalate_to_human", reason="lost_package",
                                  summary=f"{d['order_id']} ({titles_all}) shows delivered on {d.get('delivered_date')} but the "
                                          "customer never received it. Please investigate with the carrier and replace or refund.")
            if st.intent == "cancel":
                if d["status"] == "processing":
                    return self._call("escalate_to_human", reason="out_of_scope",
                                      summary=f"Customer asked to cancel {d['order_id']} ({titles_all}); it is still processing.")
                st.reset_task()
                if d["status"] == "shipped":
                    return self._say(f"Ah, {titles_all} has already shipped, so it's too late to cancel. Once it arrives you can "
                                     "send it back for a refund, and I'll happily help with that.")
                return self._say(f"{titles_all} was already delivered, so there's nothing left to cancel. Want me to start a return instead?")
            if d["status"] == "delivered":
                st.reset_task()
                return self._say(f"{titles_all} was already delivered, so the address can't change now. Anything else I can help with?")
            to = d.get("ship_to", "").split(",")[0]
            return self._call("escalate_to_human", reason="out_of_scope",
                              summary=f"Customer wants to change the delivery address on {d['order_id']} ({titles_all}, "
                                      f"currently to {to}, status {d['status']}).")

        if st.intent == "status":
            titles = titles_all
            plural = " and " in titles
            dest = destination(d, ctx.get("customer_name"))
            if d["status"] == "shipped":
                msg = (f"Good news{', ' + first if first else ''}: {titles} {'have' if plural else 'has'} shipped and "
                       f"{'are on their' if plural else 'is on its'} way {dest}! "
                       f"{d['carrier']}'s latest scan says \"{d.get('last_scan', 'in transit')}\", and it should arrive "
                       f"{nice_date(d['estimated_delivery'])} (order {d['order_id']}).")
                if d.get("gift_note"):
                    msg += " Your gift note is tucked inside, too."
                msg += " Want me to email you the tracking number?" if voice else f" Tracking number: {d['tracking_number']}."
            elif d["status"] == "processing":
                msg = (f"{titles} {'are' if plural else 'is'} still being lovingly packed in our warehouse (order {d['order_id']}) and should arrive "
                       f"by {nice_date(d['estimated_delivery'])}. It hasn't shipped yet, so a human agent can still change "
                       "or cancel it if you need.")
            else:
                msg = (f"{titles} {'were' if plural else 'was'} delivered {dest} on {nice_date(d['delivered_date'])} (order {d['order_id']}). "
                       "If it's not there, tell me and I'll get someone on it right away.")
            st.reset_task()
            return self._say(msg)

        # ---- return flow
        pv = st.preview or {}
        if "_confirmed" in pv:
            c = pv["_confirmed"]; st.reset_task()
            if "error" in c:
                return self._say("Something went wrong submitting that return: " + c["error"])
            return self._say(f"Done! Your return is in, reference {c['rma_number']}. A prepaid label is on its way to "
                             f"{c['label_emailed_to']}, and your refund of {money(c['refund_amount'])} goes back to your "
                             f"{c['refund_to']}. {c['refund_timeline']}")
        if pv.get("_fresh"):
            pv["_fresh"] = False
            if "error" in pv:
                msg = pv["error"]; st.reset_task()
                return self._say(msg)
            if not pv.get("can_return") and pv["ineligible_items"] and all(
                    i["reason"].startswith("A return was already requested") for i in pv["ineligible_items"]):
                rmas = ", ".join(f"{i.get('title')} ({i['reason'].split('(')[-1].rstrip(').')})" for i in pv["ineligible_items"])
                st.reset_task()
                return self._say(f"Good news: you already have a return in for {rmas}. Nothing new was submitted.")
            if not pv.get("can_return"):
                reasons = " ".join(friendly_reason(i) for i in pv["ineligible_items"])
                st.reset_task()
                return self._say(f"I'm really sorry{', ' + first if first else ''}, but I can't start a return for that one. "
                                 f"{reasons} If you think that's a mistake, I can bring in a specialist to take a look.")
            items = ", ".join(f"{i['title']} ({money(i['price'])})" for i in pv["eligible_items"])
            fee = (f"There's a {money(pv['label_fee'])} return label fee, so your refund would be "
                   if pv["label_fee"] else "Return shipping is free, so your refund would be ")
            extra = " You could also choose a free replacement instead." if pv.get("replacement_option") else ""
            skipped = "".join(f" Note: {i.get('title')} isn't eligible ({i['reason']})" for i in pv["ineligible_items"])
            opener = {"damaged": "Oh no, a damaged book is the worst kind of plot twist. ",
                      "defective": "Missing pages are a cliffhanger nobody asked for. ",
                      "wrong_item": "That's not the story you ordered! ",
                      "changed_mind": "Totally fair, not every book is your book. "}.get(st.reason, "")
            return self._say(f"{opener}Here's what I can do for {d['order_id']}: return {items}. {fee}"
                             f"{money(pv['refund_amount'])} to your {pv['refund_to']}.{extra}{skipped} "
                             "Tap Confirm on the card, or just say yes.")
        if pv.get("confirmation_id"):
            if st.affirmed:
                return self._call("confirm_return", confirmation_id=pv["confirmation_id"])
            if st.negated:
                st.reset_task()
                return self._say("No problem, nothing's been submitted. Anything else I can help with?")
            return self._say("Just to be sure: would you like me to submit this return? Yes or no is fine.")

        if d["status"] != "delivered" and not pv:
            st.reset_task()
            if d["status"] == "processing":
                st.offer = ("cancel", d["order_id"])
                return self._say(f"Plot twist: {titles_all} hasn't even left our warehouse yet (order {d['order_id']}), so "
                                 "there's nothing to send back. A teammate can cancel it instead, though. Want me to set that up?")
            return self._say(f"{titles_all} is still on its way (order {d['order_id']}), so it can't be returned just yet. "
                             "Once it arrives, come back and I'll set up the return in a minute.")
        if not st.item_ids and st.title_hits:
            hits = [i["item_id"] for i in d["items"] if i["title"] in st.title_hits]
            st.item_ids = hits or None
        if not st.item_ids:
            if len(d["items"]) == 1:
                st.item_ids = [d["items"][0]["item_id"]]
            else:
                st.item_ids = self._match_items(st.last_user, d["items"])
                if not st.item_ids:
                    st.awaiting = "items"
                    names = " and ".join(i["title"] for i in d["items"])
                    return self._say(f"Order {d['order_id']} has {names}. Which one would you like to send back?")
        if not st.reason:
            st.awaiting = "reason"
            chosen = " and ".join(i["title"] for i in d["items"] if i["item_id"] in st.item_ids)
            return self._say(f"Got it: {chosen} from order {d['order_id']}. What's the reason for the return? "
                             "If it arrived damaged or it's the wrong book, return shipping is on us.")
        return self._call("start_return", order_id=d["order_id"], item_ids=st.item_ids, reason=st.reason)
