"""FastAPI server: serves the web chat and a small JSON API."""
from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from .agent import Agent, make_provider  # noqa: E402
from .memory import SessionStore  # noqa: E402
from .store import OrderDB  # noqa: E402
from .tools import Toolbox  # noqa: E402

STATIC = Path(__file__).parent.parent / "static"

app = FastAPI(title="Bookly Support Agent")
import os  # noqa: E402

# Persist returns/tickets across restarts by default. Delete bookly.sqlite to reset the demo.
toolbox = Toolbox(OrderDB(os.getenv("BOOKLY_DB_PATH", str(Path(__file__).parent.parent / "bookly.sqlite"))))
agent = Agent(make_provider(), toolbox)
store = SessionStore()

PERSONAS = {
    "garrett": ("C-1001", "Garrett Cole · signed in"),
    "james": ("C-1002", "James Ortiz · signed in"),
    "guest": (None, "Guest · not signed in"),
}


class NewSession(BaseModel):
    persona: str = "garrett"


class DecideIn(BaseModel):
    session_id: str
    confirmation_id: str
    action: str  # "confirm" | "cancel"


class ChatIn(BaseModel):
    session_id: str
    message: str
    voice: bool = False


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/offline")
@app.get("/backup")
def backup_demo() -> FileResponse:
    """The scripted backup demo (same UI, recorded replies). Also works by double-clicking the file."""
    return FileResponse(STATIC.parent / "demo" / "offline-demo.html")


@app.get("/api/info")
def info() -> dict:
    return {
        "provider": agent.provider.name,
        "model": agent.provider.model,
        "data": "SQLite" + (" (in memory)" if toolbox.db.path == ":memory:" else ""),
        "personas": [{"id": k, "label": v[1]} for k, v in PERSONAS.items()],
    }


@app.post("/api/session")
def new_session(body: NewSession) -> dict:
    if body.persona not in PERSONAS:
        raise HTTPException(400, "unknown persona")
    cid = PERSONAS[body.persona][0]
    s = store.create(toolbox.db.customers[cid] if cid else None)
    first = s.customer.name.split()[0] if s.customer else None
    greeting = (f"Hi {first}! I'm Booklyn, Bookly's resident bookworm. I can see your orders, so just tell me "
                "what's up: tracking, returns, or anything about shipping and your account.") if first else (
                "Hi! I'm Booklyn, Bookly's resident bookworm. I can track an order, start a return, or answer "
                "questions about shipping and your account. What can I do for you?")
    return {"session_id": s.session_id, "greeting": greeting}


@app.post("/api/chat")
def chat(body: ChatIn) -> dict:
    s = store.get(body.session_id)
    if not s:
        raise HTTPException(404, "session not found; start a new conversation")
    text = body.message.strip()[:2000]
    if not text:
        raise HTTPException(400, "empty message")
    if not s.lock.acquire(blocking=False):
        raise HTTPException(409, "still working on your previous message")
    try:
        s.voice = body.voice
        return _with_state(s, agent.respond(s, text))
    finally:
        s.lock.release()


@app.post("/api/decide")
def decide(body: DecideIn) -> dict:
    """Confirm/Cancel buttons on the return card. Goes straight to the tool, never through the LLM."""
    s = store.get(body.session_id)
    if not s:
        raise HTTPException(404, "session not found; start a new conversation")
    if body.action not in ("confirm", "cancel"):
        raise HTTPException(400, "action must be confirm or cancel")
    if not s.lock.acquire(blocking=False):
        raise HTTPException(409, "still working on your previous message")
    try:
        return _with_state(s, agent.decide(s, body.confirmation_id, body.action))
    finally:
        s.lock.release()


def _with_state(s, out: dict) -> dict:
    out["card"] = toolbox.card_for(s)
    out["case"] = {
        "verified_orders": sorted(s.case.verified_order_ids),
        "pending_confirmations": list(s.case.pending_returns),
        "completed_returns": [r["rma_number"] for r in s.case.completed_returns],
        "escalation_ticket": s.case.escalation_ticket,
    }
    return out
