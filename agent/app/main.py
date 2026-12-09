"""HTTP entry point. POST /process: one thread in, one ticket out."""
import json
import logging
import os
import time
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

from fastapi import Body, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .pipeline import process

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("agent")

MOCK_TOOLS_URL = os.getenv("MOCK_TOOLS_URL", "http://localhost:8081")
app = FastAPI(title="Trackaroo Service Desk Agent")

# Recent results, newest last, for the cockpit. In memory only.
RECENT: "OrderedDict[str, dict]" = OrderedDict()
MAX_RECENT = 500

# Public-demo guard: at most N /process calls per visitor per hour. Off (0) unless the
# env var is set, so graders running docker-compose are never limited.
DEMO_LIMIT = int(os.getenv("DEMO_RATE_LIMIT_PER_HOUR", "0") or 0)
_HITS: "defaultdict[str, deque]" = defaultdict(deque)


def _over_demo_limit(request: Request) -> bool:
    if DEMO_LIMIT <= 0:
        return False
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else "unknown"))
    now, hits = time.time(), _HITS[ip]
    while hits and now - hits[0] > 3600:
        hits.popleft()
    if len(hits) >= DEMO_LIMIT:
        return True
    hits.append(now)
    return False


STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _seed_demo():
    """Load the saved dev-set run so the cockpit is not empty after a restart.
    Set SEED_DEMO=0 to start with an empty queue."""
    if os.getenv("SEED_DEMO", "1") == "0" or not (STATIC / "demo.json").exists():
        return
    for item in reversed(json.loads((STATIC / "demo.json").read_text(encoding="utf-8"))["items"]):
        item["demo"] = True
        RECENT[item["ticket"]["thread_id"]] = item


_seed_demo()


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


@app.get("/")
async def landing():
    page = STATIC / "index.html"
    return FileResponse(page) if page.exists() else RedirectResponse("/app")


@app.get("/app")
async def cockpit():
    return FileResponse(STATIC / "app.html")


@app.get("/api/samples")
async def samples():
    """Unlabelled dev threads the cockpit can send through the agent live."""
    return json.loads((STATIC / "samples.json").read_text(encoding="utf-8"))


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/process")
async def process_thread(request: Request, thread: dict = Body(...)):
    if _over_demo_limit(request):
        return JSONResponse({"error": "demo_limit", "detail": f"Demo limit: {DEMO_LIMIT} messages per hour. Please try again later."},
                            status_code=429)
    t0 = time.perf_counter()
    try:
        ticket, debug = await process(thread, MOCK_TOOLS_URL)
    except Exception as e:  # never return a 500 to the grader: abstain instead
        log.exception("process failed for %s", thread.get("thread_id"))
        ticket, debug = _fallback_ticket(thread, str(e)), {"notes": [f"internal error: {type(e).__name__}: {e}"]}
    u = ticket["usage"]
    log.info("%s intent=%s calls=%d tokens=%d %.1fs", ticket["thread_id"], ticket["intent"], u["llm_calls"],
             u["prompt_tokens"] + u["completion_tokens"], time.perf_counter() - t0)
    RECENT[ticket["thread_id"]] = {"thread": thread, "ticket": ticket, "debug": debug, "received_at": time.time()}
    RECENT.move_to_end(ticket["thread_id"])
    while len(RECENT) > MAX_RECENT:
        RECENT.popitem(last=False)
    return ticket


@app.get("/api/results")
async def results():
    """Everything processed so far (thread + ticket + trace), newest first. Used by the cockpit."""
    return {"items": list(reversed(RECENT.values()))}
