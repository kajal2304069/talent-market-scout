"""Assembles the LangGraph StateGraph.

            +--------+    +----------------+  unclear   +---------+
 START ---> | intake | -> | assess_request | ---------> | clarify | (interrupt #1) --+
            +--------+    +----------------+            +---------+                 |
                                  | clear                                           |
                                  v  <----------------------------------------------+
                            +-------------+   approve_plan?   +--------------+
                            | plan_search | ----------------> | approve_plan | (interrupt #2)
                            +-------------+                   +--------------+
                                  |                                   |
                                  v                                   v
                            +-----------------+  too few (<2 retries) +----------+
                            | fetch_postings  | --------------------> | broaden  |--+
                            +-----------------+ <---------------------+----------+  |
                                  | enough, or retries used up            ^----------+
                                  v  Send() x N batches (parallel)
                            +---------------+   +----------------+   +-------------+   +----------+
                            | analyse_batch | ->| merge_analysis | ->| write_brief | ->| finalize | -> END
                            +---------------+   +----------------+   +-------------+   +----------+
"""
from __future__ import annotations

from typing import Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore

from .config import get_settings
from .llm import Models
from .memory import load_store
from .nodes import Nodes, make_routers
from .state import ScoutState
from .tools import search_jobs


def build_graph(models: Optional[Models] = None, jobs_tool=None, checkpointer=None,
                store: Optional[BaseStore] = None, settings=None):
    s = settings or get_settings()
    models = models or Models.from_settings(s)
    jobs_tool = jobs_tool or search_jobs
    nodes = Nodes(models, jobs_tool, s)
    route_clarity, route_after_plan, route_after_fetch = make_routers(s)

    g = StateGraph(ScoutState)
    for name in ("intake", "assess_request", "clarify", "plan_search", "approve_plan", "fetch_postings",
                 "broaden", "analyse_batch", "merge_analysis", "write_brief", "finalize", "cannot_proceed"):
        g.add_node(name, getattr(nodes, name))

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_request")
    g.add_conditional_edges("assess_request", route_clarity, ["clarify", "plan_search", "cannot_proceed"])
    g.add_edge("clarify", "assess_request")                       # re-check after the user answers
    g.add_conditional_edges("plan_search", route_after_plan, ["approve_plan", "fetch_postings"])
    g.add_edge("approve_plan", "fetch_postings")
    g.add_conditional_edges("fetch_postings", route_after_fetch, ["broaden", "analyse_batch", "merge_analysis"])
    g.add_edge("broaden", "fetch_postings")                       # the retry loop
    g.add_edge("analyse_batch", "merge_analysis")                 # fan-in after parallel batches
    g.add_edge("merge_analysis", "write_brief")
    g.add_edge("write_brief", "finalize")
    g.add_edge("finalize", END)
    g.add_edge("cannot_proceed", END)

    return g.compile(checkpointer=checkpointer or MemorySaver(), store=store if store is not None else load_store(s.memory_path))
