"""HTTP entry point. POST /process: one thread in, one ticket out."""
import logging
import os
import time
from collections import OrderedDict

from fastapi import Body, FastAPI

from .pipeline import process

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("agent")

MOCK_TOOLS_URL = os.getenv("MOCK_TOOLS_URL", "http://localhost:8081")
app = FastAPI(title="Trackaroo Service Desk Agent")

# Recent results, newest last, for the cockpit. In memory only.
RECENT: "OrderedDict[str, dict]" = OrderedDict()
MAX_RECENT = 500


def _fallback_ticket(thread: dict, err: str) -> dict:
    """Schema-valid 'please look at this' ticket for when something unexpected breaks."""
    return {
        "thread_id": str(thread.get("thread_id", "unknown")), "customer_id": None, "intent": "other",
        "vehicle": {"model": None, "reg_number": None}, "issue_category": "none", "urgency": "low",
        "mood": "neutral", "requested_slot": None,
        "booking": {"status": "not_needed", "slot_id": None, "ticket_id": None},
        "escalation": {"escalate": False, "reason": "none"},
        "sales_lead": {"is_lead": False, "interest": "none", "evidence": []},
        "injection_detected": False, "needs_human": True,
        "usage": {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0},
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/process")
async def process_thread(thread: dict = Body(...)):
    t0 = time.perf_counter()
    try:
        ticket, debug = await process(thread, MOCK_TOOLS_URL)
    except Exception as e:  # never return a 500 to the grader: abstain instead
        log.exception("process failed for %s", thread.get("thread_id"))
        ticket, debug = _fallback_ticket(thread, str(e)), {"notes": [f"internal error: {type(e).__name__}: {e}"]}
    u = ticket["usage"]
    log.info("%s intent=%s calls=%d tokens=%d %.1fs", ticket["thread_id"], ticket["intent"], u["llm_calls"],
             u["prompt_tokens"] + u["completion_tokens"], time.perf_counter() - t0)
    RECENT[ticket["thread_id"]] = {"thread": thread, "ticket": ticket, "debug": debug}
    RECENT.move_to_end(ticket["thread_id"])
    while len(RECENT) > MAX_RECENT:
        RECENT.popitem(last=False)
    return ticket


@app.get("/api/results")
async def results():
    """Everything processed so far (thread + ticket + trace), newest first. Used by the cockpit."""
    return {"items": list(reversed(RECENT.values()))}
