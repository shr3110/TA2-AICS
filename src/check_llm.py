"""Diagnose LLM setup:  python -m src.check_llm"""
import os
from dotenv import load_dotenv
load_dotenv()
from openai import OpenAI

base, model, key = os.getenv("LLM_BASE_URL"), os.getenv("LLM_MODEL"), os.getenv("LLM_API_KEY")
print("LLM_PROVIDER :", os.getenv("LLM_PROVIDER"))
print("LLM_BASE_URL :", repr(base))
print("LLM_MODEL    :", repr(model))
print("LLM_API_KEY  :", "set (%d chars)" % len(key) if key else "MISSING")
if not base or not key or not model:
    raise SystemExit("\n.env is missing a value above (or .env is not in this folder / has quotes or spaces).")

client = OpenAI(base_url=base, api_key=key)
try:
    names = [m.id for m in client.models.list()]
    print("\nModels your key can use (first 40):")
    for n in names[:40]:
        print("  ", n)
    print("\nYour LLM_MODEL is listed:", any(model == n or n.endswith("/" + model) for n in names))
except Exception as e:
    print("\nCould not list models:", e)

try:
    r = client.chat.completions.create(model=model, max_tokens=20,
        messages=[{"role": "user", "content": "Say OK"}])
    print("\nTEST CALL OK ->", r.choices[0].message.content)
except Exception as e:
    print("\nTEST CALL FAILED ->", e)
