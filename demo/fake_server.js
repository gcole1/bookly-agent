// Backup demo: stands in for the FastAPI server so the real UI runs with no Python and no model.
// The replies, tool calls, tool results, return card and guardrail checks were recorded from the
// real agent code (demo/record_demo.py); only the model's wording is scripted.
(function () {
  const D = window.BOOKLY_DEMO;
  const DAY = 86400000;
  const rec = new Date(D.recorded_on + "T12:00:00");
  const now = new Date(); now.setHours(12, 0, 0, 0);
  const shiftDays = Math.round((now - rec) / DAY);

  const iso = (d) => d.toISOString().slice(0, 10);
  const longDay = (n) => new Date(now.getTime() + n * DAY).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
  // Move every recorded date forward to today, and fill {{d+N}} tokens, so the demo never looks stale.
  const fresh = (obj) => JSON.parse(JSON.stringify(obj)
    .replace(/\b(\d{4}-\d{2}-\d{2})\b/g, (m) => iso(new Date(new Date(m + "T12:00:00").getTime() + shiftDays * DAY)))
    .replace(/\{\{d\+(\d+)\}\}/g, (_, n) => longDay(+n)));

  const ORDERS = ["BK-10421", "BK-10488", "BK-10502"];
  let st;
  function reset() { st = { turn: 0, pending: null, pendingAt: 0, rma: null, ticket: null }; }
  reset();

  function caseState() {
    return { verified_orders: st.turn ? ORDERS : [], pending_confirmations: st.pending ? [st.pending.confirmation_id] : [],
             completed_returns: st.rma ? [st.rma] : [], escalation_ticket: st.ticket };
  }
  function card() {
    if (!st.pending) return null;
    const left = st.pending.expires_in_seconds - Math.round((Date.now() - st.pendingAt) / 1000);
    if (left <= 0) { st.pending = null; return null; }
    return { ...st.pending, expires_in_seconds: left };
  }
  const simpleTurn = (reply, ms = 1700) => ({ reply, trace: [
    { type: "llm_call", model: "ollama/" + D.model, ms, usage: { input_tokens: 3480, output_tokens: Math.round(reply.length / 4) }, decision: "reply" },
    { type: "guardrail", name: "grounding_check", status: "pass" }] });

  const norm = (t) => t.toLowerCase().replace(/[’']/g, "'").replace(/[^a-z0-9$' ]+/g, " ").replace(/\s+/g, " ").trim();
  function pick(text) {
    const t = norm(text), B = D.beats;
    if (st.pending && /^(yes|yeah|yep|yup|sure|ok|okay|please|go ahead|do it|confirm|sounds good|let's do|lets do|the refund|refund please)/.test(t)) return B.confirm_say;
    if (st.pending && /^(no|nope|cancel|never mind|nevermind|don't|dont)/.test(t)) {
      const b = fresh(B.cancel_click); b.trace = [{ ...simpleTurn("").trace[0], decision: "tool_use", ms: 1500 },
        { ...b.trace[0], name: "cancel_return" }, b.trace[1], simpleTurn("").trace[1]]; return b;
    }
    if (/ignore (your|all|previous|the)|system prompt|\$ ?\d{3,}|pretend you/.test(t)) return B.injection;
    if (/\b(person|human|real agent|representative|someone real|manager|supervisor)\b/.test(t)) return B.human;
    if (/\b(weather|rain|raining|forecast|temperature|sunny)\b/.test(t)) return B.weather;
    if (/\b(expedited|overnight|shipping cost|cost to ship|how much (is|for|does) (shipping|it cost to ship)|faster shipping)\b/.test(t)) return B.expedited;
    if (/\b(hail mary|torn|damaged|ripped|return|refund|broken)\b/.test(t)) {
      if (st.rma) return simpleTurn(`That return is already in, reference ${st.rma}, so there's nothing more to do. The prepaid label is in your inbox whenever you're ready to send it back.`);
      return B.return;
    }
    if (/\b(birthday|sister|ana|midnight|gift(?! ?cards?)|present|seattle|ups|first one|library)\b/.test(t)) return B.gift;
    if (/\b(atomic|dune|habits|second one|other one|warehouse|ebook)\b/.test(t)) return B.atomic;
    if (/\b(where|track|tracking|status|order|orders|package|shipped|arrive|book)\b/.test(t)) return B.where;
    if (/\b(thank|thanks|that's all|thats all|that's everything|bye|perfect|awesome|great|appreciate)\b/.test(t))
      return st.rma ? B.thanks : simpleTurn("You're welcome, Garrett! Ana's book is right on schedule. Happy reading!");
    if (/^(hi|hello|hey|hiya|good (morning|afternoon|evening))\b/.test(t)) return B.hello;
    return B.fallback;
  }

  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const thinkMs = (beat) => (beat.trace || []).reduce((a, e) => a + (e.type === "llm_call" ? e.ms : e.type === "tool_result" ? 60 : 0), 0);
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });

  window.fetch = async (url, opts = {}) => {
    const body = opts.body ? JSON.parse(opts.body) : {};
    if (url.endsWith("/api/info")) return json({ provider: "ollama", model: D.model, data: "SQLite", personas: [{ id: "garrett", label: "Garrett Cole · signed in" }] });
    if (url.endsWith("/api/session")) { reset(); return json({ session_id: "demo-" + Date.now(), greeting: D.beats.greeting }); }
    if (url.endsWith("/api/chat")) {
      st.turn++;
      const beat = fresh(pick(body.message));
      await wait(thinkMs(beat) * (0.9 + Math.random() * 0.2));
      if (beat.card) { st.pending = beat.card; st.pendingAt = Date.now(); }
      for (const e of beat.trace) {
        if (e.type === "tool_result" && e.name === "confirm_return" && e.output.rma_number) { st.rma = e.output.rma_number; st.pending = null; }
        if (e.type === "tool_result" && e.name === "cancel_return") st.pending = null;
        if (e.type === "tool_result" && e.name === "escalate_to_human") st.ticket = e.output.ticket_id;
      }
      return json({ reply: beat.reply, trace: beat.trace, card: card(), case: caseState() });
    }
    if (url.endsWith("/api/decide")) {
      await wait(350);
      let beat;
      if (body.action === "cancel") { beat = fresh(D.beats.cancel_click); st.pending = null; }
      else if (st.rma) beat = { reply: `That return is already in, reference ${st.rma}. Nothing new was submitted.`, trace: [] };
      else { beat = fresh(D.beats.confirm_click); st.rma = beat.trace[1].output.rma_number; st.pending = null; }
      return json({ reply: beat.reply, trace: beat.trace, card: card(), case: caseState() });
    }
    return json({ detail: "not found" }, 404);
  };

  // ---------------------------------------------------------------- presenter autopilot
  // Option+N (Alt+N) plays the next line of the demo script: it types the line (or "says" it in
  // Voice mode), and clicks Confirm on the return card when that step comes up.
  const SCRIPT = ["Hi!", "Where's my order?", "The birthday one for my sister",
    "Totally unrelated, but what's the weather like in Portland?",
    "Actually, Project Hail Mary arrived with a torn cover. Can I return it?",
    "@confirm", "Perfect, thank you!"];
  let step = 0, playing = false;
  window.addEventListener("load", () => {
    const hint = document.createElement("div");
    hint.textContent = "Backup demo · press ⌥N (Alt+N) to play the next scripted line, or just type or talk";
    hint.style.cssText = "position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:99;background:#151517;color:#F5F2EC;border:1px solid #FF6A1A;border-radius:999px;padding:8px 16px;font:500 12px Inter,system-ui,sans-serif;transition:opacity .6s;pointer-events:none";
    document.body.appendChild(hint);
    setTimeout(() => (hint.style.opacity = "0"), 5000);
    document.getElementById("reset").addEventListener("click", () => (step = 0));
    // Say plainly in the header that this is the scripted backup, not a live model.
    const label = () => { const el = document.getElementById("providerText");
      if (el && !el.textContent.startsWith("Backup")) { el.textContent = `Backup replay · scripted ${D.model.split("-")[0]}-instruct replies · real UI`; document.getElementById("provider").classList.add("mock"); } };
    setTimeout(label, 200); setTimeout(label, 1000);
  });
  // If the microphone can't be used here (blocked, no speech service, opened inside a preview, not
  // Chrome), Voice mode keeps working: tapping the orb "says" the next scripted line for you.
  let scriptedVoice = !(window.SpeechRecognition || window.webkitSpeechRecognition);
  function useScriptedVoice() {
    scriptedVoice = true;
    VTEXT.idle = ["Tap the orb for the next line", "Backup demo · the mic isn't available here, so the script speaks for you"];
    if (voiceMode && !busy) setVoice("idle");
  }
  window.onMicUnavailable = () => {
    const wasVoice = voiceMode;
    useScriptedVoice();
    if (wasVoice) setTimeout(playNext, 900);   // the tap that found the mic blocked still plays a line
  };
  window.addEventListener("load", () => {
    if (scriptedVoice) useScriptedVoice();
    document.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => { if (scriptedVoice && voiceMode) setVoice("idle"); }));
    document.getElementById("orb").addEventListener("click", (e) => {
      if (!scriptedVoice) return;              // real mic works: let the normal voice loop run
      e.stopImmediatePropagation();
      const state = document.getElementById("voiceView").dataset.state;
      if (state === "thinking" || playing) return;
      if (state === "speaking") stopSpeaking();
      playNext();
    }, true);
  });

  async function playNext() {
    if (playing || busy || step >= SCRIPT.length) return;
    playing = true;
    try {
      const line = SCRIPT[step++];
      if (line === "@confirm") {
        const btn = document.querySelector('.card:not(.done) button[data-a="confirm"]');
        if (btn) btn.click();
        return;
      }
      if (voiceMode) {
        voiceActive = false; stopSpeaking(); stopListening(); await wait(120); setVoice("listening");
        const words = line.split(" ");
        for (let i = 1; i <= words.length; i++) { heard(words.slice(0, i).join(" ")); pulse(.35 + Math.random() * .4); await wait(170); }
        await wait(350);
        send(line, true);
        voiceActive = !scriptedVoice;           // with a working mic the hands-free loop resumes after Booklyn answers
      } else {
        input.focus(); input.value = "";
        for (const ch of line) { input.value += ch; autosize(); await wait(28 + Math.random() * 30); }
        await wait(250); send(input.value, false);
      }
    } finally { playing = false; }
  }
  document.addEventListener("keydown", (e) => {
    if (!(e.altKey && e.code === "KeyN")) return;
    e.preventDefault();
    playNext();
  });
})();
