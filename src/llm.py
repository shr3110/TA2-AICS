"""Single LLM wrapper used by baseline AND agentic systems (same model/settings for both).

Extras for the 11-day project:
  * on-disk response cache (.llm_cache/)  -> re-runs are free, evaluation can resume after a
    quota error, and the demo still works offline for questions that were run before.
    Disable with LLM_CACHE=0.
  * LLM_MIN_INTERVAL (seconds) spaces real API calls apart to respect free-tier rate limits
    (e.g. LLM_MIN_INTERVAL=6 for ~10 requests/minute).
  * STATS counts real calls vs cache hits (used for latency / cost notes).
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

load_dotenv()
PROVIDER = os.getenv("LLM_PROVIDER", "openai_compat")   # "anthropic" or "openai_compat"
MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
TEMPERATURE = 0.0
MAX_TOKENS = 1024
JSON_MAX_TOKENS = 4096      # JSON answers (claims/verdicts) are longer; reasoning models also spend tokens thinking

USE_CACHE = os.getenv("LLM_CACHE", "1") == "1"
CACHE_DIR = Path(os.getenv("LLM_CACHE_DIR", ".llm_cache"))
MIN_INTERVAL = float(os.getenv("LLM_MIN_INTERVAL", "0"))
STATS = {"calls": 0, "cache_hits": 0}
_last_call = 0.0


def _cache_path(system: str, user: str, max_tokens: int) -> Path:
    key = json.dumps([PROVIDER, MODEL, TEMPERATURE, max_tokens, system, user], ensure_ascii=False)
    return CACHE_DIR / (hashlib.sha256(key.encode("utf-8")).hexdigest() + ".json")


def _throttle() -> None:
    global _last_call
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()


def _call_raw(system: str, user: str, max_tokens: int) -> str:
    if PROVIDER == "anthropic":
        import anthropic  # imported lazily so tests can run without a key
        _throttle()
        msg = anthropic.Anthropic().messages.create(
            model=MODEL, max_tokens=max_tokens, temperature=TEMPERATURE,
            system=system, messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in msg.content if b.type == "text")
    # OpenAI-compatible endpoint: works for Gemini, Groq, Ollama, OpenAI, ...
    from openai import OpenAI
    client = OpenAI(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY") or "none",
                    timeout=60, max_retries=0)
    for attempt in range(5):                       # free tiers rate-limit / get busy; back off and retry
        try:
            _throttle()
            r = client.chat.completions.create(
                model=MODEL, temperature=TEMPERATURE, max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
            return r.choices[0].message.content or ""
        except Exception as e:
            transient = any(c in str(e) for c in ("429", "500", "502", "503", "504", "timed out", "Timeout"))
            if attempt == 4 or not transient:
                raise
            time.sleep(5 * (attempt + 1))
    return ""


def call_llm(system: str, user: str, max_tokens: int = MAX_TOKENS) -> str:
    path = _cache_path(system, user, max_tokens) if USE_CACHE else None
    if path is not None and path.exists():
        try:
            STATS["cache_hits"] += 1
            return json.loads(path.read_text(encoding="utf-8"))["text"]
        except Exception:
            STATS["cache_hits"] -= 1                # unreadable cache entry -> fall through to a real call
    STATS["calls"] += 1
    text = _call_raw(system, user, max_tokens)
    if path is not None and text.strip():
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"model": MODEL, "text": text}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return text


def call_json(system: str, user: str, schema: type[BaseModel], fallback: BaseModel,
              max_tokens: int = JSON_MAX_TOKENS) -> BaseModel:
    """Ask for JSON, validate with Pydantic, retry parsing once, else return a safe fallback.

    The retry uses a different prompt (so it is not served from the cache) and never raises on bad JSON.
    """
    base = user + "\n\nReturn ONLY valid JSON matching this schema:\n" + json.dumps(schema.model_json_schema())
    for attempt in range(2):
        prompt = base if attempt == 0 else base + "\n\nYour previous reply was not valid JSON. Reply with the JSON object only."
        try:
            raw = call_llm(system, prompt, max_tokens)
            m = re.search(r"\{.*\}", raw, re.S)
            return schema.model_validate_json(m.group(0) if m else raw)
        except (ValidationError, ValueError):
            continue
    return fallback
