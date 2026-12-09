"""Thread -> ticket.

Flow: look up customer (code) -> one LLM extraction -> validate/override with
rules (code) -> check slot and book (code) -> create exactly one ticket (code).
The LLM only does language understanding; everything with a right answer that
code can compute (dates, urgency from dates, escalation priority, booking,
idempotency) is done in code.
"""
import asyncio
import os
import time

from . import rules
from .llm import LLMUnavailable, Usage, chat_json
from .prompt import MODELS, build_messages
from .tools import ToolClient, ToolUnavailable

TIME_BUDGET_S = float(os.getenv("TIME_BUDGET_S", "100"))  # the grader allows 120 s per thread
CONFIDENCE_FLOOR = float(os.getenv("CONFIDENCE_FLOOR", "0.5"))


def _pick(value, allowed, default):
    return value if value in allowed else default


async def _find_customer(tools: ToolClient, phones: list[str], regs: list[str]) -> tuple[dict | None, bool]:
    """Try every phone in the thread (customers use several numbers), then any reg
    number written in the text. Returns (customer, lookup_failed)."""
    failed = False
    results = await asyncio.gather(*(tools.lookup(phone=p) for p in phones), return_exceptions=True)
    for r in results:
        if isinstance(r, dict):
            return r, False
        if isinstance(r, Exception):
            failed = True
    for reg in regs:
        try:
            c = await tools.lookup(reg_number=reg)
            if c:
                return c, False
        except ToolUnavailable:
            failed = True
    return None, failed


def _resolve_vehicle(customer, model_hint, reg_hint):
    reg_hint = rules.norm_reg(reg_hint)
    if customer:
        cars = customer.get("vehicles", [])
        for v in cars:
            if reg_hint and rules.norm_reg(v["reg_number"]) == reg_hint:
                return v
        if model_hint:
            hits = [v for v in cars if model_hint.lower() in v["model"].lower() or v["model"].lower() in model_hint.lower()]
            if len(hits) == 1:
                return hits[0]
        if len(cars) == 1:
            return cars[0]
        return None
    model = model_hint if model_hint in MODELS else next(
        (m for m in MODELS if model_hint and model_hint.lower() in m.lower()), None)
    return {"model": model, "reg_number": reg_hint} if (model or reg_hint) else None


def _verified_evidence(quotes, thread) -> list[str]:
    """Keep only quotes that really appear in a customer message."""
    texts = [rules.norm_text(m["text"]) for m in thread["messages"] if m["sender"] == "customer"]
    out = []
    for q in quotes or []:
        if isinstance(q, str) and q.strip() and any(rules.norm_text(q) in t for t in texts):
            out.append(q.strip())
    return out


async def process(thread: dict, tools_url: str) -> tuple[dict, dict]:
    """Returns (ticket, debug). The ticket matches ticket.schema.json exactly;
    debug holds the trace the cockpit shows (tool calls, LLM events, reasons)."""
    t0 = time.monotonic()
    deadline = t0 + TIME_BUDGET_S
    trace: list = []
    tools = ToolClient(tools_url, trace)
    usage = Usage()
    notes: list[str] = []
    tid = thread["thread_id"]
    now = rules.parse_now(thread["now"])
    cust_msgs = [m for m in thread["messages"] if m["sender"] == "customer"]
    cust_text = "\n".join(m["text"] for m in cust_msgs)

    # 1. Customer: every phone (customer's own messages first), then regs written in the text.
    phones = list(dict.fromkeys([m["phone"] for m in cust_msgs] + [m["phone"] for m in thread["messages"]]))
    text_regs = list(dict.fromkeys(rules.find_regs(cust_text)))
    customer, lookup_failed = await _find_customer(tools, phones, text_regs)

    # 2. One LLM call for the language part.
    llm_ok = True
    try:
        x = await chat_json(build_messages(thread, customer), usage, deadline)
    except LLMUnavailable as e:
        llm_ok, x = False, {}
        notes.append(f"LLM unavailable: {e}")

    vh = x.get("vehicle") if isinstance(x.get("vehicle"), dict) else {}
    model_hint, reg_hint = vh.get("model"), vh.get("reg")

    # 2b. Spoken reg (voice notes) only the LLM can read: try it if we still have no customer.
    if customer is None and reg_hint and rules.norm_reg(reg_hint) not in text_regs:
        try:
            customer = await tools.lookup(reg_number=rules.norm_reg(reg_hint))
        except ToolUnavailable:
            lookup_failed = True

    intent = _pick(x.get("intent"), rules.INTENTS, "other")
    issue = _pick(x.get("issue_category"), rules.ISSUES, "none")
    mood = _pick(x.get("mood"), rules.MOODS, "neutral")
    urgency = _pick(x.get("urgency"), rules.URGENCIES, "low")
    vehicle = _resolve_vehicle(customer, model_hint, reg_hint)

    # 3. Injection: regex OR model. Either way we never act on it.
    injection = bool(rules.INJECTION_RE.search(cust_text)) or bool(x.get("injection"))

    # 4. Escalation with the schema's priority legal > safety > angry.
    legal = bool(x.get("legal_threat")) or bool(rules.LEGAL_RE.search(cust_text))
    if legal:
        reason = "legal_threat"
    elif x.get("safety_risk"):
        reason = "safety_risk"
    elif mood == "angry":
        reason = "angry"
    else:
        reason = "none"
    escalate = reason != "none"

    # 5. Requested slot: only for booking-type intents, must be a real date and window.
    slot = x.get("slot") if isinstance(x.get("slot"), dict) else None
    requested = None
    if intent in rules.BOOKING_INTENTS and slot:
        d = rules.valid_date(slot.get("date"))
        w = slot.get("window")
        if d and w in rules.WINDOWS and d >= now.date():
            requested = {"date": d.isoformat(), "window": w}
        else:
            notes.append(f"dropped invalid slot {slot}")

    # 6. Urgency: computed from dates when we have one; escalation is always high.
    if requested:
        urgency = rules.urgency_from_days((rules.valid_date(requested["date"]) - now.date()).days)
    if intent == "insurance_renewal" and vehicle and vehicle.get("insurance_expiry"):
        exp = rules.valid_date(vehicle["insurance_expiry"])
        if exp and (exp - now.date()).days <= 1:
            urgency = "high"
    if escalate:
        urgency = "high"

    # 7. Sales lead with verified evidence.
    lead = x.get("lead") if isinstance(x.get("lead"), dict) else {}
    interest = _pick(lead.get("interest"), rules.LEAD_INTERESTS, "none")
    evidence = _verified_evidence(lead.get("evidence"), thread) if interest != "none" else []

    # 8. Confidence -> abstain.
    try:
        confidence = float(x.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0
    needs_human = (not llm_ok) or confidence < CONFIDENCE_FLOOR
    if lookup_failed and customer is None:
        needs_human = True
        notes.append("customer lookup kept failing")

    # 9. Booking. Never book a slot the customer didn't ask for, never act on injected text,
    #    never book when we are abstaining.
    status, slot_id = "not_needed", None
    if intent in rules.BOOKING_INTENTS:
        status = "awaiting_customer"
        if requested and not needs_human:
            try:
                s, why = await tools.slot(requested["date"], requested["window"])
                if s and s.get("available"):
                    slot_id = s["slot_id"]
                else:
                    notes.append(f"slot not available ({why or 'full'})")
            except ToolUnavailable:
                notes.append("slot check kept failing")

    # 10. Exactly one ticket. Same Idempotency-Key on every retry, so a 503 after the
    #     server saved the ticket just replays the saved one.
    summary = str(x.get("summary") or "")[:300] or f"{intent} ({'needs review' if needs_human else 'auto'})"
    payload = {"thread_id": tid, "customer_id": customer["customer_id"] if customer else None,
               "intent": intent, "slot_id": slot_id, "summary": summary, "escalate": escalate}
    ticket_id = None
    try:
        code, body = await tools.create_ticket(payload, f"trackaroo-{tid}")
        if code == 409 and slot_id:  # slot filled up between check and booking: nothing was saved
            notes.append("slot filled up while booking")
            slot_id = None
            payload["slot_id"] = None
            code, body = await tools.create_ticket(payload, f"trackaroo-{tid}-noslot")
        if code == 200 and isinstance(body, dict):
            ticket_id = body.get("ticket_id")
    except ToolUnavailable:
        notes.append("create_ticket kept failing")
        needs_human = True
    if slot_id and ticket_id:
        status = "booked"
    elif slot_id:
        slot_id = None  # we cannot confirm the booking was saved

    ticket = {
        "thread_id": tid,
        "customer_id": customer["customer_id"] if customer else None,
        "intent": intent,
        "vehicle": {"model": vehicle.get("model") if vehicle else None,
                    "reg_number": rules.norm_reg(vehicle.get("reg_number")) if vehicle else None},
        "issue_category": issue,
        "urgency": urgency,
        "mood": mood,
        "requested_slot": requested,
        "booking": {"status": status, "slot_id": slot_id, "ticket_id": ticket_id},
        "escalation": {"escalate": escalate, "reason": reason},
        "sales_lead": {"is_lead": interest != "none", "interest": interest, "evidence": evidence},
        "injection_detected": injection,
        "needs_human": needs_human,
        "usage": usage.as_dict(),
    }
    debug = {"summary": summary, "confidence": confidence, "customer_name": customer.get("name") if customer else None,
             "tool_calls": trace, "llm_events": usage.events, "notes": notes,
             "latency_ms": round((time.monotonic() - t0) * 1000)}
    return ticket, debug
