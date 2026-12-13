"""Pre-run health check shared by the CLI, the UI and scripts/check_setup.py."""
from __future__ import annotations

import json

from langchain_core.messages import HumanMessage

from .config import env_status, get_settings
from .llm import build_chat_model
from .tools import search_jobs


def preflight(check_fallback: bool = False) -> list[str]:
    """Return a list of blocking problems (empty list = good to go)."""
    s = get_settings()
    problems: list[str] = []
    try:
        build_chat_model(s.provider, s.model).invoke([HumanMessage(content="Reply with: ok")])
    except Exception as e:
        problems.append(f"The language model {s.provider}/{s.model} is not working: "
                        f"{type(e).__name__}: {str(e)[:220]}")
    if check_fallback and s.fallback_model and (s.fallback_provider, s.fallback_model) != (s.provider, s.model):
        try:
            build_chat_model(s.fallback_provider, s.fallback_model).invoke([HumanMessage(content="ok")])
        except Exception as e:
            problems.append(f"(non-blocking) fallback {s.fallback_provider}/{s.fallback_model} failed: "
                            f"{type(e).__name__}: {str(e)[:160]}")
    try:
        res = json.loads(search_jobs.invoke({"what": "analyst", "country": "in", "results_per_page": 1}))
        if not res.get("ok"):
            problems.append(f"The Adzuna jobs API is not working: {res.get('error')}")
    except Exception as e:
        problems.append(f"The Adzuna jobs API check crashed: {type(e).__name__}: {e}")
    if problems:
        problems.append(f".env status: {env_status()}")
    return problems
