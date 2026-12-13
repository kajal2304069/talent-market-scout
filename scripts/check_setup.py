"""Check that your keys and model names work BEFORE running the agent.

    python scripts/check_setup.py              # test LLM + fallback + Adzuna
    python scripts/check_setup.py --list-models  # also list models your Google key can use
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import HumanMessage  # noqa: E402

from talent_scout.config import env_status, get_settings  # noqa: E402
from talent_scout.llm import build_chat_model  # noqa: E402
from talent_scout.tools import search_jobs  # noqa: E402


def check_llm(label, provider, model):
    if not model:
        print(f"[skip] {label}: no model configured")
        return None
    try:
        out = build_chat_model(provider, model).invoke([HumanMessage(content="Reply with the single word: ok")])
        print(f"[ OK ] {label}: {provider}/{model} -> {str(out.content)[:30]!r}")
        return True
    except Exception as e:
        print(f"[FAIL] {label}: {provider}/{model}\n       {type(e).__name__}: {str(e)[:300]}")
        return False


def list_google_models():
    try:
        import google.generativeai as genai  # noqa: F401
    except ImportError:
        genai = None
    import requests
    key = os.getenv("GOOGLE_API_KEY", "")
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": key, "pageSize": 200}, timeout=20)
    if r.status_code != 200:
        print(f"Could not list models (HTTP {r.status_code}): {r.text[:200]}")
        return
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    print("Google models your key can use (put one in LLM_MODEL):")
    for n in names:
        print("  ", n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-models", action="store_true")
    args = ap.parse_args()
    s = get_settings()
    print(f".env: {env_status()}")
    ok_primary = check_llm("primary LLM", s.provider, s.model)
    if (s.fallback_provider, s.fallback_model) != (s.provider, s.model):
        check_llm("fallback LLM", s.fallback_provider, s.fallback_model)
    res = json.loads(search_jobs.invoke({"what": "data analyst", "where": "Bangalore", "country": "in",
                                         "results_per_page": 3}))
    if res.get("ok"):
        print(f"[ OK ] Adzuna: {res['count']} matching ads, {len(res['results'])} returned")
    else:
        print(f"[FAIL] Adzuna: {res.get('error')}")
    if args.list_models:
        list_google_models()
    if not ok_primary:
        print("\nPrimary LLM failed: fix LLM_PROVIDER / LLM_MODEL / key in .env before running the agent.")
        sys.exit(1)


if __name__ == "__main__":
    main()
