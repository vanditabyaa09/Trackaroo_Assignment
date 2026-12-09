"""One small client for every allowed free provider.

Groq, Gemini (AI Studio), OpenRouter and Ollama all expose an OpenAI-compatible
/chat/completions endpoint, so a single code path covers them; only the base URL
changes. Rate limits (HTTP 429) are handled by waiting for `retry-after` when it
is short, otherwise falling back to the next configured model.
"""
import asyncio
import json
import os
import random
import re
import time
from dataclasses import dataclass, field

import httpx

BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/v1",
}
MAX_WAIT_PER_429_S = 20.0


class LLMUnavailable(Exception):
    pass


@dataclass
class Usage:
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    events: list = field(default_factory=list)  # human-readable log for the cockpit

    def as_dict(self):
        return {"llm_calls": self.llm_calls, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens}


def _config():
    provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
    if provider not in BASE_URLS:
        raise LLMUnavailable(f"unknown LLM_PROVIDER {provider!r}")
    models = [os.getenv("LLM_MODEL", "").strip()]
    models += [m.strip() for m in os.getenv("LLM_FALLBACK_MODELS", "").split(",") if m.strip()]
    models = [m for m in dict.fromkeys(models) if m]
    if not models:
        raise LLMUnavailable("LLM_MODEL is not set")
    return provider, models, os.getenv("LLM_API_KEY", "")


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)  # tolerate stray prose around the object
        if m:
            return json.loads(m.group(0))
        raise


def _retry_after(r: httpx.Response) -> float:
    h = r.headers.get("retry-after")
    try:
        return float(h)
    except (TypeError, ValueError):
        pass
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", r.text)  # Groq puts it in the message too
    if m:
        return int(m.group(1) or 0) * 60 + float(m.group(2))
    return 5.0


async def chat_json(messages: list[dict], usage: Usage, deadline: float, max_tokens: int = 900) -> dict:
    """Send one chat request and return the parsed JSON object.

    `deadline` is a time.monotonic() value; we never wait past it.
    """
    provider, models, key = _config()
    url = BASE_URLS[provider] + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    async with httpx.AsyncClient(timeout=45.0) as client:
        for model in models:
            body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens,
                    "response_format": {"type": "json_object"}}
            if "gpt-oss" in model:
                body["reasoning_effort"] = "low"  # reasoning tokens count against our budget
            for attempt in range(3):
                if time.monotonic() > deadline:
                    raise LLMUnavailable("time budget used up")
                try:
                    r = await client.post(url, headers=headers, json=body)
                except (httpx.TimeoutException, httpx.TransportError) as e:
                    usage.events.append(f"{model}: network error {type(e).__name__}")
                    await asyncio.sleep(1 + random.random())
                    continue
                if r.status_code == 429:
                    wait = _retry_after(r)
                    usage.events.append(f"{model}: rate limited (429), retry-after {wait:.1f}s")
                    if wait > MAX_WAIT_PER_429_S or time.monotonic() + wait > deadline:
                        break  # long limit (e.g. daily quota): go to the next model
                    await asyncio.sleep(wait + random.uniform(0, 0.5))
                    continue
                if r.status_code >= 500:
                    usage.events.append(f"{model}: HTTP {r.status_code}")
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                if r.status_code != 200:
                    # 400 json_validate_failed etc. A retry sometimes works; anything else moves on.
                    usage.events.append(f"{model}: HTTP {r.status_code} {r.text[:120]}")
                    if "json_validate_failed" in r.text and attempt == 0:
                        continue
                    break
                data = r.json()
                u = data.get("usage") or {}
                usage.llm_calls += 1
                usage.prompt_tokens += int(u.get("prompt_tokens") or 0)
                usage.completion_tokens += int(u.get("completion_tokens") or 0)
                content = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
                try:
                    out = _parse_json(content)
                    usage.events.append(f"{model}: ok")
                    return out
                except (json.JSONDecodeError, ValueError):
                    usage.events.append(f"{model}: reply was not valid JSON")
                    continue
    raise LLMUnavailable("all models failed or were rate limited")
