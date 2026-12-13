"""Graph nodes and routing functions.

Each node takes the typed state and returns a *partial* state update. Dependencies (models, jobs tool)
are injected so the whole graph can be run offline in tests with fakes.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.store.base import BaseStore
from langgraph.types import Send, interrupt
from pydantic import ValidationError

from . import analysis as A
from . import prompts as P
from .config import Settings, get_settings
from .llm import Models, StructuredOutputError, structured_call
from .memory import NAMESPACE
from .render import render_markdown
from .schemas import (CURRENCY_BY_COUNTRY, BatchSkills, BroadenSuggestion, ClarityAssessment, HiringOutlook,
                      HiringRequest, Insight, LLMBrief, MarketBrief, Recommendations, RunNotes, SalaryBand,
                      SearchPlan)
from .state import ScoutState

ROLE_Q = "What job title or role are you hiring for?"
LOC_Q = "Which location should I look at (city, region or country)?"
MAX_TOTAL_TOOL_CALLS = 16


def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def analysis_pool(state: ScoutState) -> list[dict]:
    """Postings that go to analysis: title matches only (LLM relevance check follows).

    Edge case: if nothing matches by title but we did fetch something, analyse the lot and let the LLM
    relevance flag filter - better than returning an empty brief for an oddly-titled role.
    """
    pool = state.get("postings", [])
    matched = [p for p in pool if p.get("title_match")]
    return matched or pool


def split_batches(pool: list[dict], threshold: int, size: int) -> list[list[dict]]:
    if len(pool) <= threshold:
        return [pool] if pool else []
    return [pool[i:i + size] for i in range(0, len(pool), size)]


class Nodes:
    def __init__(self, models: Models, jobs_tool, settings: Optional[Settings] = None, today: Optional[date] = None):
        self.models = models
        self.jobs_tool = jobs_tool
        self.s = settings or get_settings()
        self.today = today or date.today()

    # ================================================================== Step 1: intake
    def intake(self, state: ScoutState, *, store: Optional[BaseStore] = None) -> dict:
        req = HiringRequest(**(state.get("request") or {}))
        user_id = state.get("user_id") or "default"
        prefs: dict = {}
        if store is not None:
            item = store.get((NAMESPACE, user_id), "prefs")
            prefs = item.value if item else {}
        notes = []
        if not req.currency and prefs.get("currency"):
            req.currency = prefs["currency"]
            notes.append(f"Currency {req.currency} taken from your remembered preferences.")
        return {"request": req.model_dump(), "user_id": user_id, "clarify_rounds": 0, "retries": 0,
                "needs_clarification": False, "assumptions": notes, "status": "intake"}

    # ================================================================== Step 2: is it clear?
    def assess_request(self, state: ScoutState) -> dict:
        req = HiringRequest(**state["request"])
        rounds = state.get("clarify_rounds", 0)

        # deterministic guard: we cannot search without a role and a location
        missing = []
        if not req.role:
            missing.append(ROLE_Q)
        if not req.location:
            missing.append(LOC_Q)
        if missing and rounds < self.s.max_clarify_rounds:
            return {"needs_clarification": True, "pending_questions": missing}
        if rounds >= self.s.max_clarify_rounds:
            note = (f"Clarification limit reached after {rounds} round(s); proceeding with the most likely "
                    f"interpretation of the answers given.")
            return {"needs_clarification": False, "pending_questions": [], "assumptions": [note]}

        msgs = [SystemMessage(content=P.CLARIFY_SYSTEM),
                HumanMessage(content=f"<request>{_j(req.model_dump())}</request>\n"
                                     f"<answers>{_j(state.get('qa', []))}</answers>\n"
                                     f"<round>{rounds + 1}</round>")]

        def check(a: ClarityAssessment) -> Optional[str]:
            if not a.is_clear and not a.questions:
                return "is_clear is false but no questions were given"
            return None

        try:
            a = structured_call(self.models, ClarityAssessment, msgs, validator=check)
        except StructuredOutputError:
            return {"needs_clarification": False, "pending_questions": [],
                    "warnings": ["Could not assess request ambiguity (LLM failure); proceeding without clarifying."]}
        if a.is_clear:
            return {"needs_clarification": False, "pending_questions": []}
        return {"needs_clarification": True, "pending_questions": [q.strip() for q in a.questions][:3]}

    # ================================================================== Step 2: HUMAN-IN-THE-LOOP pause #1
    def clarify(self, state: ScoutState) -> dict:
        questions = state["pending_questions"][:3]
        rounds = state.get("clarify_rounds", 0)
        # Execution stops here. The graph state is saved by the checkpointer. When the caller invokes the graph
        # with Command(resume=<answers>) this node re-runs from the top and interrupt() returns the answers.
        # (So: no side effects above this line.)
        answers = interrupt({"type": "clarify", "round": rounds + 1, "questions": questions})
        pairs = normalise_answers(questions, answers)
        req = HiringRequest(**state["request"])
        for p in pairs:  # answers to the two mandatory questions fill the request directly
            if p["question"] == ROLE_Q and p["answer"]:
                req.role = p["answer"]
            if p["question"] == LOC_Q and p["answer"]:
                req.location = p["answer"]
        return {"qa": pairs, "clarify_rounds": rounds + 1, "needs_clarification": False,
                "pending_questions": [], "request": req.model_dump()}

    # ================================================================== Step 3a: plan
    def plan_search(self, state: ScoutState, *, store: Optional[BaseStore] = None) -> dict:
        req = HiringRequest(**state["request"])
        prefs = {}
        if store is not None:
            item = store.get((NAMESPACE, state.get("user_id", "default")), "prefs")
            prefs = item.value if item else {}
        msgs = [SystemMessage(content=P.PLAN_SYSTEM.format(target=self.s.default_target, today=self.today.isoformat())),
                HumanMessage(content=f"<request>{_j(req.model_dump())}</request>\n"
                                     f"<answers>{_j(state.get('qa', []))}</answers>\n"
                                     f"<prefs>{_j(prefs)}</prefs>")]

        def check(p: SearchPlan) -> Optional[str]:
            return None if p.location.strip() else "location must not be empty"

        notes: list[str] = []
        try:
            plan = structured_call(self.models, SearchPlan, msgs, validator=check)
        except StructuredOutputError:
            plan = SearchPlan(title_variants=[" ".join(filter(None, [req.seniority, req.role]))],
                              location=req.location, country=prefs.get("country", "us"),
                              target_postings=self.s.default_target)
            notes.append("Planner LLM failed; used the raw request as the search plan "
                         f"(country assumed '{plan.country}').")
        if req.work_mode and not plan.work_mode_hint:
            plan.work_mode_hint = req.work_mode
        notes += plan.assumptions
        return {"plan": plan.model_dump(), "plan_history": [plan.model_dump()], "assumptions": notes,
                "status": "planned"}

    # ================================================================== Step 3a': HUMAN-IN-THE-LOOP pause #2 (optional)
    def approve_plan(self, state: ScoutState) -> dict:
        plan = state["plan"]
        decision = interrupt({"type": "approve_plan", "plan": plan})
        edits = extract_plan_edits(decision)
        if not edits:
            return {"assumptions": ["User approved the search plan as drafted."]}
        try:
            new = SearchPlan(**{**plan, **edits})
        except ValidationError as e:
            return {"warnings": [f"Plan edits rejected ({e.errors()[0]['msg']}); kept the original plan."]}
        return {"plan": new.model_dump(), "plan_history": [new.model_dump()],
                "assumptions": [f"User edited the search plan: {', '.join(sorted(edits))}."]}

    # ================================================================== Step 3b: gather (model-driven tool calling)
    def fetch_postings(self, state: ScoutState) -> dict:
        plan = SearchPlan(**state["plan"])
        pool = list(state.get("postings", []))
        dupes = state.get("duplicates_removed", 0)
        api_total = state.get("api_total", 0)
        log: list[str] = []
        stats = {"calls": 0, "errors": 0}

        def run_tool(args: dict) -> dict:
            """Execute one tool call safely; merge results into the pool; return a compact summary."""
            nonlocal pool, dupes, api_total
            args = dict(args)
            if args.get("country", "").lower() != plan.country:
                args["country"] = plan.country  # never let the model drift to another market
            stats["calls"] += 1
            try:
                raw = self.jobs_tool.invoke(args)
                res = json.loads(raw) if isinstance(raw, str) else raw
            except Exception as e:  # tool/validation failure: report to the model, never crash the run
                res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:150]}"}
            if not res.get("ok"):
                stats["errors"] += 1
                log.append(f"search_jobs({args.get('what')!r}, p{args.get('page', 1)}) failed: {res.get('error')}")
                return {"ok": False, "error": res.get("error"), "total_unique": len(pool)}
            before = len(pool)
            pool, d = A.merge_postings(pool, res.get("results", []))
            dupes += d
            api_total = max(api_total, int(res.get("count", 0)))
            got = len(res.get("results", []))
            log.append(f"search_jobs({args.get('what')!r}, {args.get('where')!r}, p{args.get('page', 1)}): "
                       f"{got} returned, {len(pool) - before} new, {d} duplicates")
            return {"ok": True, "returned": got, "new_unique": len(pool) - before, "duplicates": d,
                    "total_unique": len(pool), "api_reports_total_matching": res.get("count", 0)}

        # ---- the model decides which tool calls to make ------------------------------------------
        model_ok = False
        try:
            bound = self.models.primary.bind_tools([self.jobs_tool])
            msgs: list = [SystemMessage(content=P.FETCH_SYSTEM),
                          HumanMessage(content=f"<plan>{_j(plan.model_dump())}</plan>\n"
                                               f"Target unique postings: {plan.target_postings}. "
                                               f"Already collected: {len(pool)}.")]
            for _ in range(self.s.max_tool_rounds):
                ai: AIMessage = bound.invoke(msgs)
                msgs.append(ai)
                calls = getattr(ai, "tool_calls", None) or []
                if not calls or stats["calls"] >= MAX_TOTAL_TOOL_CALLS:
                    break
                for tc in calls:
                    summary = run_tool(tc["args"]) if stats["calls"] < MAX_TOTAL_TOOL_CALLS else \
                        {"ok": False, "error": "tool-call budget exhausted"}
                    msgs.append(ToolMessage(content=_j(summary), tool_call_id=tc["id"], name=tc["name"]))
            model_ok = stats["calls"] > 0
        except Exception as e:
            log.append(f"Tool-calling model failed ({type(e).__name__}: {str(e)[:120]}); using the plan directly.")

        # ---- safety net: model made no usable calls -> execute the plan deterministically ------------------
        if not model_ok:
            if stats["calls"] == 0:
                log.append("Model made no tool calls; executing the search plan directly.")
            for v in plan.title_variants:
                for page in (1, 2):
                    r = run_tool({"what": v, "where": plan.location, "country": plan.country, "page": page,
                                  "max_days_old": plan.max_days_old, "title_only": plan.title_only,
                                  "distance_km": plan.distance_km})
                    if not r.get("ok") or r.get("returned", 0) < 50:
                        break

        variants = plan.title_variants
        for p in pool:
            p["title_match"] = A.title_matches(p["title"], variants)
        relevant = sum(p["title_match"] for p in pool)
        warns = []
        if stats["calls"] and stats["errors"] == stats["calls"]:
            warns.append("Every jobs-API call failed in this fetch round (rate limit, timeout or bad credentials).")
        elif stats["errors"]:
            warns.append(f"{stats['errors']} of {stats['calls']} jobs-API calls failed and were skipped.")
        return {"postings": pool, "relevant_count": relevant, "duplicates_removed": dupes, "api_total": api_total,
                "fetch_log": log, "warnings": warns, "status": "fetched"}

    # ================================================================== Step 3c: broaden
    def broaden(self, state: ScoutState) -> dict:
        plan = SearchPlan(**state["plan"])
        retries = state.get("retries", 0) + 1
        extra: list[str] = []
        try:
            sug = structured_call(
                self.models, BroadenSuggestion,
                [SystemMessage(content=P.BROADEN_SYSTEM),
                 HumanMessage(content=f"<plan>{_j(plan.model_dump())}</plan>\n"
                                      f"Relevant postings found so far: {state.get('relevant_count', 0)}")])
            extra = sug.extra_title_variants
        except StructuredOutputError:
            pass
        words = plan.title_variants[0].split()
        if len(words) > 2:  # deterministic fallback: drop leading modifier ("Senior Data Analyst" -> "Data Analyst")
            extra.append(" ".join(words[1:]))
        new = plan.model_copy(update={
            "title_variants": _dedupe_ci(plan.title_variants + extra)[:8],
            "max_days_old": min(plan.max_days_old * 2, 120),
            "distance_km": min((plan.distance_km or 0) + 50, 200),
            "title_only": plan.title_only and retries < 2,
        })
        changes = (f"Broadened search (attempt {retries}/{self.s.max_retries}): date window "
                   f"{plan.max_days_old}d -> {new.max_days_old}d, radius -> {new.distance_km}km, "
                   f"{len(new.title_variants) - len(plan.title_variants)} extra title variant(s)"
                   f"{', matching descriptions too' if plan.title_only and not new.title_only else ''}.")
        return {"plan": new.model_dump(), "plan_history": [new.model_dump()], "retries": retries,
                "fetch_log": [changes], "assumptions": [changes]}

    # ================================================================== Step 4: analyse (one parallel branch per batch)
    def analyse_batch(self, payload: dict) -> dict:
        postings, role = payload["postings"], payload["role"]
        warnings: list[str] = []
        items = self._extract(postings, role, warnings, depth=0)
        return {"batch_results": [{"batch_id": payload["batch_id"], "n_postings": len(postings), "items": items}],
                "warnings": warnings}

    def _extract(self, postings: list[dict], role: str, warnings: list[str], depth: int) -> list[dict]:
        ids = {p["id"] for p in postings}
        slim = [{"id": p["id"], "title": p["title"], "description": p.get("description", "")[:self.s.desc_chars]}
                for p in postings]
        msgs = [SystemMessage(content=P.BATCH_SYSTEM.format(role=role)),
                HumanMessage(content=f"<postings>{_j(slim)}</postings>")]

        def check(b: BatchSkills) -> Optional[str]:
            good = [i for i in b.items if i.id in ids]
            if len(good) < 0.5 * len(postings):
                return f"returned only {len(good)} valid items for {len(postings)} postings; one item per posting id"
            return None

        try:
            out = structured_call(self.models, BatchSkills, msgs, validator=check)
            return [i.model_dump() for i in out.items if i.id in ids]
        except StructuredOutputError as exc:
            if exc.rate_limited:
                warnings.append(f"Skill extraction was skipped for {len(postings)} postings because the model's "
                                f"quota was exceeded; they count toward demand and pay but not toward skills. "
                                f"Wait a minute and re-run, or use a model with a higher quota.")
                return []
            if depth < 2 and len(postings) > 8:  # smaller prompts are more reliable: split and retry halves
                mid = len(postings) // 2
                return (self._extract(postings[:mid], role, warnings, depth + 1)
                        + self._extract(postings[mid:], role, warnings, depth + 1))
            warnings.append(f"Skill extraction failed for {len(postings)} postings; they count toward demand and "
                            f"pay but not toward skills.")
            return []

    def merge_analysis(self, state: ScoutState) -> dict:
        plan = SearchPlan(**state["plan"])
        results = state.get("batch_results", [])
        a = A.merge_batches(analysis_pool(state), results, CURRENCY_BY_COUNTRY[plan.country], self.today)
        a.pop("postings_analysed", None)
        a["n_batches"] = max(len(results), 1)
        a["thin"] = state.get("relevant_count", 0) < self.s.min_postings
        warns = []
        if a["n_without_llm_result"]:
            warns.append(f"{a['n_without_llm_result']} postings had no skill-extraction result.")
        if a["n_dropped_irrelevant"]:
            warns.append(f"{a['n_dropped_irrelevant']} postings were judged not to be this role and excluded.")
        return {"analysis": a, "n_batches": a["n_batches"], "warnings": warns, "status": "analysed"}

    # ================================================================== Step 5: brief
    def write_brief(self, state: ScoutState) -> dict:
        a = state["analysis"]
        req = HiringRequest(**state["request"])
        plan = SearchPlan(**state["plan"])
        s = a["salary"]
        role = plan.title_variants[0]
        location = plan.location
        facts = A.build_facts(a, role=role, location=location, api_total=state.get("api_total", 0),
                              retries_exhausted_thin=a["thin"] and state.get("retries", 0) >= self.s.max_retries)
        warnings: list[str] = []
        if a["thin"]:
            warnings.append(
                f"Only {state.get('relevant_count', 0)} relevant postings were found "
                f"(minimum wanted: {self.s.min_postings}) after {state.get('retries', 0)} broadening attempt(s); "
                f"treat all findings as directional.")
        if req.currency and req.currency.upper() != s["currency"]:
            warnings.append(f"Pay is reported in {s['currency']}, the currency of this market; "
                            f"no conversion to {req.currency.upper()} was applied.")
        if req.work_mode:
            warnings.append(f"Work mode '{req.work_mode}' was noted, but the Adzuna API has no remote/on-site filter, "
                            f"so results are NOT filtered by it.")
        if s["n_outliers_dropped"]:
            warnings.append(f"{s['n_outliers_dropped']} implausible salary value(s) were dropped as outliers.")

        narrative: Optional[LLMBrief] = None
        if a["n_analysed"] >= 5:
            narrative, w = self._narrative(role, location, facts, a)
            warnings += w
        else:
            warnings.append(f"Only {a['n_analysed']} postings could be analysed; no narrative generated.")

        by_id = {f["id"]: f for f in facts}
        if narrative:
            insights = [Insight(statement=i.statement, confidence=by_id[i.fact_id]["confidence"],
                                evidence_postings=by_id[i.fact_id]["n_postings"], fact_id=i.fact_id)
                        for i in narrative.insights]
            summary, title = narrative.summary, narrative.suggested_title
            outlook = HiringOutlook(rating=narrative.outlook, reason=narrative.outlook_reason)
        else:  # deterministic fallback: facts verbatim and a rule-based outlook
            insights = [Insight(statement=f["text"], confidence=f["confidence"], evidence_postings=f["n_postings"],
                                fact_id=f["id"]) for f in facts[:8]]
            n = a["n_analysed"]
            summary = (f"{n} relevant postings were analysed for {role} in {location}. "
                       f"See the insights below for the computed figures." if n else
                       f"No usable postings were found for {role} in {location}.")
            title = (a["titles"][0]["title"] if a["titles"] else role)
            rating, why = A.rule_based_outlook(a)
            outlook = HiringOutlook(rating=rating, reason=why)
        outlook.confidence = A.confidence(a["n_analysed"], n_analysed=a["n_analysed"],
                                          retries_exhausted_thin=a["thin"] and state.get("retries", 0) >= self.s.max_retries)

        band = None
        note = None
        n_used = s.get("n_used", 0)
        if s["median"] is not None and n_used >= 5:
            band = SalaryBand(currency=s["currency"], low=s["p25"], median=s["median"], high=s["p75"],
                              basis_postings=n_used)
            if n_used < A.MEDIUM_MIN:
                note = f"Based on only {n_used} postings that disclose pay; treat as indicative."
        else:
            note = (f"Too few postings disclose real pay ({s['n_disclosing']} of {a['n_analysed']}) "
                    f"to recommend a salary band.")
        recs = Recommendations(suggested_title=title, salary_band=band, salary_note=note,
                               top_skills=[x["skill"] for x in a["skills"][:8]])

        models_log = list(self.models.log)
        notes = RunNotes(
            questions_and_answers=state.get("qa", []), postings_fetched=len(state.get("postings", [])),
            postings_analysed=a["n_analysed"], duplicates_removed=state.get("duplicates_removed", 0),
            search_retries=state.get("retries", 0), batches=a.get("n_batches", 1),
            assumptions=list(dict.fromkeys(state.get("assumptions", []))),
            warnings=list(dict.fromkeys(state.get("warnings", []) + warnings + models_log)),
            data_source=("MOCK: synthetic data, NOT real postings"
                         if "mock" in getattr(self.jobs_tool, "name", "") else "Adzuna API"))
        brief = MarketBrief(role=role, location=location, generated_on=self.today.isoformat(), summary=summary,
                            insights=insights, recommendations=recs, hiring_outlook=outlook, run_notes=notes,
                            metrics={"demand": a["demand"], "salary": a["salary"], "skills": a["skills"],
                                     "common_titles": a["titles"], "facts": facts})
        return {"brief": brief.model_dump(), "brief_markdown": render_markdown(brief), "status": "done"}

    def _narrative(self, role: str, location: str, facts: list[dict], a: dict) -> tuple[Optional[LLMBrief], list[str]]:
        ids = {f["id"] for f in facts}
        title_nums = [float(t["postings"]) for t in a["titles"]]

        def check(b: LLMBrief) -> Optional[str]:
            bad_ids = [i.fact_id for i in b.insights if i.fact_id not in ids]
            if bad_ids:
                return f"unknown fact_id(s) {bad_ids}; use only {sorted(ids)}"
            text = " ".join([b.summary, b.outlook_reason, *[i.statement for i in b.insights]])
            bad = A.ungrounded_numbers(text, facts, title_nums)
            if bad:
                return f"these numbers are not in the facts: {bad}. Use only numbers that appear in the facts."
            if len(b.summary) > 700:
                return "summary is too long: 2-3 sentences"
            return None

        facts_json = _j([{"id": f["id"], "fact": f["text"], "postings_behind_it": f["n_postings"]} for f in facts])
        msgs = [SystemMessage(content=P.BRIEF_SYSTEM),
                HumanMessage(content=f"<role>{role}</role>\n<location>{location}</location>\n"
                                     f"<common_titles>{_j(a['titles'])}</common_titles>\n<facts>{facts_json}</facts>")]
        try:
            return structured_call(self.models, LLMBrief, msgs, validator=check), []
        except StructuredOutputError:
            return None, ["The narrative could not be generated reliably; insights show the computed facts verbatim."]

    # ================================================================== finalise + abort
    def finalize(self, state: ScoutState, *, store: Optional[BaseStore] = None) -> dict:
        """Persist preferences to the long-term Store so later runs can reuse them."""
        if store is not None:
            ns = (NAMESPACE, state.get("user_id", "default"))
            item = store.get(ns, "prefs")
            prefs = dict(item.value) if item else {}
            req = state.get("request", {})
            if req.get("currency"):
                prefs["currency"] = req["currency"].upper()
            if state.get("plan"):
                prefs["country"] = state["plan"]["country"]
            if prefs:
                store.put(ns, "prefs", prefs)
        return {}

    def cannot_proceed(self, state: ScoutState) -> dict:
        md = ("# Talent market brief: not generated\n\nI still do not have a usable role and location after "
              f"{state.get('clarify_rounds', 0)} clarification round(s). Please re-run with a specific role "
              "(e.g. \"Data Analyst\") and a location (e.g. \"Bangalore\").\n")
        return {"brief": {}, "brief_markdown": md, "status": "needs_input"}


# ============================================================================== routing functions (conditional edges)
def make_routers(s: Settings):
    def route_clarity(state: ScoutState) -> str:
        """DECISION 1: request clear? -> plan, else pause and ask."""
        if state.get("needs_clarification"):
            return "clarify"
        req = state.get("request", {})
        if not (req.get("role") and req.get("location")):
            return "cannot_proceed"
        return "plan_search"

    def route_after_plan(state: ScoutState) -> str:
        return "approve_plan" if state.get("approve_plan") else "fetch_postings"

    def route_after_fetch(state: ScoutState):
        """DECISION 2: enough postings? -> analyse (fan out), else broaden (max 2 retries)."""
        if state.get("relevant_count", 0) < s.min_postings and state.get("retries", 0) < s.max_retries:
            return "broaden"
        pool = analysis_pool(state)
        batches = split_batches(pool, s.batch_threshold, s.batch_size)
        if not batches:
            return "merge_analysis"
        role = state["plan"]["title_variants"][0]
        return [Send("analyse_batch", {"batch_id": i, "postings": b, "role": role}) for i, b in enumerate(batches)]

    return route_clarity, route_after_plan, route_after_fetch


# ============================================================================== helpers
def normalise_answers(questions: list[str], answers: Any) -> list[dict]:
    """Accept a string, list, or {question: answer} dict from the UI/CLI and pair it with the questions."""
    if isinstance(answers, dict):
        if "answers" in answers:
            answers = answers["answers"]
        else:
            return [{"question": q, "answer": str(answers.get(q, "")).strip()} for q in questions]
    if isinstance(answers, str):
        answers = [answers]
    answers = list(answers or [])
    return [{"question": q, "answer": (str(answers[i]).strip() if i < len(answers) else "")}
            for i, q in enumerate(questions)]


def _dedupe_ci(items: list[str]) -> list[str]:
    seen, out = set(), []
    for t in items:
        t = t.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def extract_plan_edits(decision: Any) -> dict:
    """Resume value for the plan pause: True | {"approved": true} | {"edits": {...}} | {field: value}."""
    if decision in (True, None) or not isinstance(decision, dict):
        return {}
    raw = decision.get("edits") if isinstance(decision.get("edits"), dict) else \
        {k: v for k, v in decision.items() if k in SearchPlan.model_fields}
    edits = dict(raw)
    if isinstance(edits.get("title_variants"), str):
        edits["title_variants"] = [t.strip() for t in edits["title_variants"].split(",") if t.strip()]
    return edits
