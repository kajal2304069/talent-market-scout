"""Typed graph state. Every field is documented because the write-up walks through them."""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class ScoutState(TypedDict, total=False):
    # ---- inputs --------------------------------------------------------------------
    user_id: str                 # key for the long-term memory Store (preferences)
    request: dict                # HiringRequest as dict: role, location, seniority, work_mode, currency
    approve_plan: bool           # when True the graph pauses a 2nd time to let the user edit the plan

    # ---- clarification loop (Step 2) -------------------------------------------------
    clarify_rounds: int          # how many pauses have happened (bounded -> no endless questioning)
    needs_clarification: bool    # routing flag read by the conditional edge
    pending_questions: list[str] # 1-3 questions shown to the user at the interrupt
    qa: Annotated[list[dict], operator.add]          # [{question, answer}] append-only transcript
    assumptions: Annotated[list[str], operator.add]  # anything we guessed; surfaces in run notes

    # ---- search + fetch (Step 3) ------------------------------------------------------
    plan: dict                   # SearchPlan as dict (current plan; replaced when broadened)
    plan_history: Annotated[list[dict], operator.add]
    postings: list[dict]         # deduped pool of Posting dicts, grows across fetch retries
    relevant_count: int          # postings whose title matches a plan variant (drives routing)
    duplicates_removed: int
    api_total: int               # largest 'count' the API reported for any query
    retries: int                 # number of broaden-and-refetch loops used (max 2)
    fetch_log: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]

    # ---- analysis (Step 4) ----------------------------------------------------------------
    batch_results: Annotated[list[dict], operator.add]  # one entry per parallel batch (Send API)
    n_batches: int
    analysis: dict               # merged, deterministic statistics

    # ---- output (Step 5) -----------------------------------------------------------------
    brief: dict                  # MarketBrief as dict
    brief_markdown: str
    status: str
