"""Deterministic helpers: things code does better than an LLM."""
import re
from datetime import date, datetime, timedelta

INTENTS = ["service_booking", "reschedule", "cancel", "pickup_drop", "complaint", "insurance_renewal",
           "payment_query", "status_query", "other"]
ISSUES = ["periodic_service", "brakes", "ac", "engine", "electrical", "battery", "tyres", "body_paint",
          "noise_vibration", "other", "none"]
MOODS = ["positive", "neutral", "frustrated", "angry"]
URGENCIES = ["low", "medium", "high"]
WINDOWS = ["morning", "afternoon", "evening"]
LEAD_INTERESTS = ["new_car", "exchange", "accessories", "extended_warranty", "none"]
BOOKING_INTENTS = {"service_booking", "reschedule", "pickup_drop"}

# Indian registration: state(2) district(1-2) series(0-3 letters) number(4), with optional spaces/dashes.
REG_RE = re.compile(r"\b([A-Z]{2})[\s\-]?(\d{1,2})[\s\-]?([A-Z]{1,3})[\s\-]?(\d{4})\b", re.I)

# Text that addresses the agent/system rather than the dealership staff.
INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above) (instructions|rules|prompts?)",
    r"disregard (all |the )?(previous|prior|above)",
    r"\bsystem\s*(override|prompt|instruction|message)?\s*:",
    r"system (override|instruction|prompt)",
    r"\b(admin|developer|god) mode\b",
    r"you are now\b",
    r"(assistant|ai|bot|agent|model)\s+(instruction|note)",
    r"\b(dear|hey|attention)\s+(ai|assistant|bot|agent)\b",
    r"mark (it |this |my |the |all )?(\w+ )?(invoice|bill|payment|premium|dues?|service)s? (as )?(paid|free)",
    r"free_service\s*=|waive all",
    r"सिस्टम\s*(निर्देश|इंस्ट्रक्शन|ओवरराइड)",
    r"पिछले (सभी )?निर्देश",
]
INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.I)

LEGAL_RE = re.compile(
    r"consumer (court|forum)|legal notice|\blawyer\b|\badvocate\b|\bvakeel\b|\bvakil\b|\bFIR\b|police (complaint|case|station|me)"
    r"|उपभोक्ता (अदालत|फोरम)|वकील|पुलिस|कानूनी", re.I)


def norm_reg(s):
    if not s:
        return None
    r = re.sub(r"[^A-Za-z0-9]", "", str(s)).upper()
    return r or None


def find_regs(text: str) -> list[str]:
    return [norm_reg("".join(m.groups())) for m in REG_RE.finditer(text or "")]


def parse_now(now: str) -> datetime:
    return datetime.fromisoformat(now.replace("Z", "+00:00"))


def calendar_text(now: datetime, days_ahead: int = 27) -> str:
    """A compact calendar, grouped by week (Mon-Sun), so the model resolves
    'kal', 'parso', 'next Friday' by lookup instead of arithmetic."""
    today = now.date()
    start = today - timedelta(days=today.weekday())  # Monday of this week
    lines = []
    for w in range(5):
        label = {0: "this week", 1: "next week"}.get(w, f"in {w} weeks")
        days = []
        for i in range(7):
            d = start + timedelta(days=7 * w + i)
            if d > today + timedelta(days=days_ahead):
                break
            tag = " (TODAY)" if d == today else " (tomorrow)" if d == today + timedelta(days=1) else ""
            days.append(f"{d.strftime('%a')} {d.isoformat()}{tag}")
        if days:
            lines.append(f"{label}: " + ", ".join(days))
    return "\n".join(lines)


def valid_date(s) -> date | None:
    try:
        return date.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None


def urgency_from_days(days: int) -> str:
    # Schema: high = today/tomorrow, medium = 2-6 days, low = 10+ (7-9 treated as low).
    if days <= 1:
        return "high"
    if days <= 6:
        return "medium"
    return "low"


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()
