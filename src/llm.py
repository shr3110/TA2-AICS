"""Single LLM wrapper used by baseline AND agentic systems (same model/settings for both)."""
import json
import os
import re
import time

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

load_dotenv()
PROVIDER = os.getenv("LLM_PROVIDER", "openai_compat")   # "anthropic" or "openai_compat"
MODEL = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
TEMPERATURE = 0.0
MAX_TOKENS = 1024


def call_llm(system: str, user: str, max_tokens: int = MAX_TOKENS) -> str:
    if PROVIDER == "anthropic":
        import anthropic  # imported lazily so tests can run without a key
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


def call_json(system: str, user: str, schema: type[BaseModel], fallback: BaseModel) -> BaseModel:
    """Ask for JSON, validate with Pydantic, retry parsing once, else return a safe fallback."""
    prompt = user + "\n\nReturn ONLY valid JSON matching this schema:\n" + json.dumps(schema.model_json_schema())
    for _ in range(2):
        try:
            raw = call_llm(system, prompt)
            m = re.search(r"\{.*\}", raw, re.S)
            return schema.model_validate_json(m.group(0) if m else raw)
        except (ValidationError, ValueError):
            continue
    return fallback