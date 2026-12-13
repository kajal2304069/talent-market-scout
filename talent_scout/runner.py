"""Drives the graph through its pauses. Used by the CLI, the sample script and tests."""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Callable, Optional

from langgraph.types import Command

# handler(interrupt_payload) -> resume value
Handler = Callable[[dict], Any]


def run_scout(graph, request: dict, handler: Handler, *, user_id: str = "default", approve_plan: bool = False,
              thread_id: Optional[str] = None, max_pauses: int = 6) -> dict:
    """Invoke the graph; while it is paused, ask `handler` and resume on the SAME thread."""
    config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    result = graph.invoke({"request": request, "user_id": user_id, "approve_plan": approve_plan}, config)
    pauses = []
    while result.get("__interrupt__"):
        if len(pauses) >= max_pauses:
            raise RuntimeError("too many pauses")
        payload = result["__interrupt__"][0].value
        pauses.append(payload)
        result = graph.invoke(Command(resume=handler(payload)), config)
    result["_pauses"] = pauses
    return result


def write_outputs(result: dict, out_dir: str) -> list[str]:
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    if result.get("brief"):
        p = os.path.join(out_dir, "brief.json")
        with open(p, "w") as f:
            json.dump(result["brief"], f, indent=2, ensure_ascii=False)
        paths.append(p)
    p = os.path.join(out_dir, "brief.md")
    with open(p, "w") as f:
        f.write(result.get("brief_markdown", ""))
    paths.append(p)
    p = os.path.join(out_dir, "questions.json")
    with open(p, "w") as f:
        json.dump({"pauses": result.get("_pauses", []), "answers_recorded": result.get("qa", [])}, f, indent=2)
    paths.append(p)
    return paths
