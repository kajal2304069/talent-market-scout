"""Long-term memory: a LangGraph Store holding per-user preferences across runs.

LangGraph's InMemoryStore lives in RAM, so we snapshot it to a small JSON file between processes.
Swap in a PostgresStore for a real deployment - the node code only uses the BaseStore interface.
"""
from __future__ import annotations

import json
import os

from langgraph.store.memory import InMemoryStore

NAMESPACE = "users"


def load_store(path: str | None = None) -> InMemoryStore:
    store = InMemoryStore()
    if path and os.path.exists(path):
        try:
            with open(path) as f:
                for user_id, prefs in json.load(f).items():
                    store.put((NAMESPACE, user_id), "prefs", prefs)
        except (OSError, ValueError):
            pass  # corrupt memory file must never break a run
    return store


def save_store(store: InMemoryStore, path: str | None) -> None:
    if not path:
        return
    data = {}
    for item in store.search((NAMESPACE,), limit=1000):
        data[item.namespace[-1]] = item.value
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass
