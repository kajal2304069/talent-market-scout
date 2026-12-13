import json
from unittest import mock

import pytest
from langchain_core.messages import AIMessage
from langgraph.store.memory import InMemoryStore
from langgraph.types import Command

from talent_scout import analysis as A
from talent_scout.graph import build_graph
from talent_scout.llm import Models, StructuredOutputError, structured_call
from talent_scout.mock import MockModel, mock_models, mock_search_jobs
from talent_scout.nodes import split_batches
from talent_scout.runner import run_scout
from talent_scout.schemas import ClarityAssessment, MarketBrief
from tests.conftest import make_bulk_tool

CFG = lambda t: {"configurable": {"thread_id": t}}  # noqa: E731


def no_pause(payload):
    raise AssertionError(f"unexpected pause: {payload}")


# ======================================================================= Step 1/5: clear request goes straight through
def test_clear_request_runs_without_pause(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    assert res["_pauses"] == [] and res["status"] == "done"
    brief = MarketBrief(**res["brief"])  # validates against the Pydantic schema
    assert brief.hiring_outlook.rating in {"Favourable", "Competitive", "Hard to fill"}
    assert brief.run_notes.questions_and_answers == []
    assert brief.insights and all(i.confidence in {"High", "Medium", "Low"} for i in brief.insights)
    assert brief.recommendations.salary_band.currency == "INR"
    assert "MOCK" in brief.run_notes.data_source
    assert "## Insights" in res["brief_markdown"]


def test_every_insight_traces_to_a_computed_fact(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    facts = {f["id"]: f for f in res["brief"]["metrics"]["facts"]}
    for ins in res["brief"]["insights"]:
        assert ins["fact_id"] in facts
        assert ins["evidence_postings"] == facts[ins["fact_id"]]["n_postings"]


def test_skill_variants_merged_in_brief(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    names = [s["skill"] for s in res["brief"]["metrics"]["skills"]]
    assert not ("Postgres" in names and "PostgreSQL" in names)


# ======================================================================= Step 2: human-in-the-loop
def test_ambiguous_request_pauses_and_resumes_on_same_thread(graph):
    cfg = CFG("t-amb")
    out = graph.invoke({"request": {"role": "Engineer", "location": "Texas"}, "user_id": "u"}, cfg)
    assert "__interrupt__" in out
    payload = out["__interrupt__"][0].value
    assert payload["type"] == "clarify" and 1 <= len(payload["questions"]) <= 3
    # state is checkpointed at the pause: next node is clarify, nothing fetched yet
    snap = graph.get_state(cfg)
    assert snap.next == ("clarify",) and not snap.values.get("postings")

    out = graph.invoke(Command(resume=["Software engineer", "Austin"]), cfg)
    assert "__interrupt__" not in out and out["status"] == "done"
    assert len(out["qa"]) == len(payload["questions"])
    assert out["plan"]["location"] == "Austin"
    assert "software" in out["plan"]["title_variants"][0].lower()
    brief = MarketBrief(**out["brief"])
    assert len(brief.run_notes.questions_and_answers) == len(payload["questions"])
    assert brief.run_notes.questions_and_answers[0]["answer"] == "Software engineer"


def test_vague_answers_do_not_loop_forever(graph):
    seen = []

    def vague(payload):
        seen.append(payload)
        return ["whatever"] * len(payload["questions"])

    res = run_scout(graph, {"role": "Engineer", "location": "Texas"}, vague)
    assert res["status"] == "done"
    assert len(seen) <= 2                                   # bounded by MAX_CLARIFY_ROUNDS
    assert any("Clarification limit" in a or "vague" in a for a in res["brief"]["run_notes"]["assumptions"])


def test_missing_location_is_asked_deterministically(graph):
    first = {}

    def h(payload):
        first.update(payload)
        return ["Pune"]

    res = run_scout(graph, {"role": "Data Analyst", "location": ""}, h)
    assert "location" in first["questions"][0].lower() and res["request"]["location"] == "Pune"


def test_unanswerable_request_ends_gracefully(graph):
    res = run_scout(graph, {"role": "", "location": ""}, lambda p: ["", ""])
    assert res["status"] == "needs_input" and "not generated" in res["brief_markdown"]


def test_plan_approval_pause_applies_edits(graph):
    seen = []

    def h(payload):
        seen.append(payload["type"])
        return {"edits": {"title_variants": "Data Analyst, BI Analyst"}}

    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, h, approve_plan=True)
    assert seen == ["approve_plan"]
    assert "BI Analyst" in res["plan"]["title_variants"]
    assert any("edited the search plan" in a for a in res["brief"]["run_notes"]["assumptions"])


def test_plan_approval_plain_yes(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, lambda p: True, approve_plan=True)
    assert res["status"] == "done"


def test_invalid_plan_edit_is_rejected_not_fatal(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"},
                    lambda p: {"edits": {"country": "zz"}}, approve_plan=True)
    assert res["status"] == "done" and res["plan"]["country"] == "in"


# ======================================================================= Step 3: retry loop
def test_niche_role_broadens_at_most_twice_then_continues(graph):
    res = run_scout(graph, {"role": "Quantum Sommelier", "location": "Austin"}, no_pause)
    assert res["retries"] == 2
    assert len(res["plan_history"]) == 3                     # original + 2 broadened plans
    assert res["plan"]["max_days_old"] > 30 and len(res["plan"]["title_variants"]) > 1
    brief = res["brief"]
    assert brief["run_notes"]["search_retries"] == 2
    assert sum("Broadened" in a for a in brief["run_notes"]["assumptions"]) == 2
    assert all(i["confidence"] != "High" for i in brief["insights"])      # <30 postings never claims High


def test_still_thin_after_retries_says_so_in_the_brief():
    g = build_graph(models=mock_models(), jobs_tool=make_bulk_tool(8, vary=False), store=InMemoryStore())
    res = run_scout(g, {"role": "Data Analyst", "location": "Pune"}, no_pause)
    assert res["retries"] == 2                                 # tried twice, never more
    b = res["brief"]
    assert any("directional" in w for w in b["run_notes"]["warnings"])
    assert b["run_notes"]["postings_analysed"] == 8 and b["hiring_outlook"]["rating"]
    assert all(i["confidence"] == "Medium" or i["confidence"] == "Low" for i in b["insights"])


def test_enough_postings_means_no_broadening(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    assert res["retries"] == 0 and len(res["plan_history"]) == 1


def test_duplicates_are_removed_and_reported(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    pool = res["postings"]
    assert len({p["id"] for p in pool}) == len(pool)
    assert len({A.dedupe_key(p) for p in pool}) == len(pool)
    assert res["brief"]["run_notes"]["duplicates_removed"] >= 1


# ======================================================================= Step 6: robustness
def test_api_failure_does_not_crash(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Flakyville"}, no_pause)
    assert res["status"] == "done"
    brief = res["brief"]
    assert brief["hiring_outlook"]["rating"] in {"Favourable", "Competitive", "Hard to fill"}
    assert brief["hiring_outlook"]["confidence"] == "Low"
    assert any("failed" in w.lower() for w in brief["run_notes"]["warnings"])
    assert brief["run_notes"]["postings_analysed"] == 0


def test_tool_exception_is_contained():
    from langchain_core.tools import tool

    @tool
    def boom_search_jobs(what: str, where: str = "", country: str = "us", page: int = 1) -> str:
        """always fails"""
        raise RuntimeError("kaboom")

    g = build_graph(models=mock_models(), jobs_tool=boom_search_jobs, store=InMemoryStore())
    res = run_scout(g, {"role": "Data Analyst", "location": "Pune"}, no_pause)
    assert res["status"] == "done" and res["brief"]["run_notes"]["postings_analysed"] == 0


def test_more_than_200_postings_are_batched_in_parallel():
    g = build_graph(models=mock_models(), jobs_tool=make_bulk_tool(450), store=InMemoryStore())
    # the approve-plan pause lets us raise the target so the agent gathers more than 200 postings
    res = run_scout(g, {"role": "Data Analyst", "location": "Bangalore"},
                    lambda p: {"edits": {"target_postings": 500}}, approve_plan=True)
    n = res["brief"]["run_notes"]["postings_analysed"]
    assert n > 200
    assert res["n_batches"] == len(res["batch_results"]) > 1
    assert sum(b["n_postings"] for b in res["batch_results"]) == n
    assert max(b["n_postings"] for b in res["batch_results"]) <= 100
    top = {s["skill"]: s["postings"] for s in res["brief"]["metrics"]["skills"]}
    assert top["SQL"] == n                                    # per-batch skill counts merged correctly


def test_split_batches_rules():
    pool = [{"id": str(i)} for i in range(450)]
    assert len(split_batches(pool[:200], 200, 100)) == 1                     # <= threshold: single batch
    b = split_batches(pool, 200, 100)
    assert [len(x) for x in b] == [100, 100, 100, 100, 50]
    assert split_batches([], 200, 100) == []


def test_hourly_and_missing_salaries_do_not_break_brief(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    s = res["brief"]["metrics"]["salary"]
    assert 0 < s["disclosure_share"] < 1 and s["median"] > 0


def test_currency_mismatch_is_flagged_not_silently_converted(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore", "currency": "USD"}, no_pause)
    assert any("no conversion" in w for w in res["brief"]["run_notes"]["warnings"])
    assert res["brief"]["recommendations"]["salary_band"]["currency"] == "INR"


def test_work_mode_limitation_is_disclosed(graph):
    res = run_scout(graph, {"role": "Data Analyst", "location": "Bangalore", "work_mode": "remote"}, no_pause)
    assert any("NOT filtered" in w for w in res["brief"]["run_notes"]["warnings"])


# ======================================================================= tool calling is model-driven
def test_model_decides_tool_calls_and_fallback_runs_plan_directly():
    class LazyModel(MockModel):
        def bind_tools(self, tools, **kw):
            class B:
                def invoke(self, messages):
                    return AIMessage(content="I will not call tools")
            return B()

    g = build_graph(models=Models(primary=LazyModel()), jobs_tool=mock_search_jobs, store=InMemoryStore())
    res = run_scout(g, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    assert res["postings"] and any("no tool calls" in l for l in res["fetch_log"])


def test_country_cannot_drift_from_plan():
    calls = []

    from langchain_core.tools import tool

    @tool
    def spy_search_jobs(what: str, where: str = "", country: str = "us", page: int = 1, max_days_old: int = 30,
                        results_per_page: int = 50, title_only: bool = True, distance_km: int | None = None) -> str:
        """spy"""
        calls.append(country)
        return json.dumps({"ok": True, "count": 0, "results": []})

    class DriftModel(MockModel):
        def bind_tools(self, tools, **kw):
            class B:
                def invoke(self, messages):
                    if any(m.type == "tool" for m in messages):
                        return AIMessage(content="done")
                    return AIMessage(content="", tool_calls=[{"name": "search_jobs", "id": "1", "args": {
                        "what": "Data Analyst", "country": "us"}}])
            return B()

    g = build_graph(models=Models(primary=DriftModel()), jobs_tool=spy_search_jobs, store=InMemoryStore())
    run_scout(g, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    assert calls and set(calls) == {"in"}


# ======================================================================= structured output reliability
class _Flaky:
    """with_structured_output().invoke raises/returns garbage for the first n calls."""

    def __init__(self, fail_times, then):
        self.n, self.then, self.calls = fail_times, then, 0

    def with_structured_output(self, schema, **kw):
        outer = self

        class R:
            def invoke(self, msgs):
                outer.calls += 1
                if outer.calls <= outer.n:
                    raise ValueError("malformed json")
                return outer.then
        return R()


GOOD = ClarityAssessment(is_clear=True)


def test_retry_on_malformed_output():
    m = Models(primary=_Flaky(1, GOOD))
    assert structured_call(m, ClarityAssessment, [], sleep=lambda s: None) is GOOD
    assert m.primary.calls == 2


def test_fallback_model_used_after_primary_exhausted():
    m = Models(primary=_Flaky(99, GOOD), fallback=_Flaky(0, GOOD))
    assert structured_call(m, ClarityAssessment, [], sleep=lambda s: None) is GOOD
    assert any("recovered on model 1" in l for l in m.log)


def test_validator_feedback_triggers_retry():
    bad = ClarityAssessment(is_clear=False, questions=[])
    seq = [bad, GOOD]

    class M:
        def with_structured_output(self, s, **kw):
            class R:
                def invoke(self, msgs):
                    return seq.pop(0)
            return R()

    out = structured_call(Models(primary=M()), ClarityAssessment, [],
                          validator=lambda a: "no questions" if (not a.is_clear and not a.questions) else None,
                          sleep=lambda s: None)
    assert out is GOOD


def test_total_failure_raises_cleanly():
    with pytest.raises(StructuredOutputError):
        structured_call(Models(primary=_Flaky(99, GOOD)), ClarityAssessment, [], sleep=lambda s: None)


def test_narrative_llm_failure_falls_back_to_facts_not_crash():
    class BrokenNarrative(MockModel):
        def with_structured_output(self, schema, **kw):
            if schema.__name__ == "LLMBrief":
                class R:
                    def invoke(self, m):
                        raise ValueError("garbage")
                return R()
            return super().with_structured_output(schema, **kw)

    g = build_graph(models=Models(primary=BrokenNarrative()), jobs_tool=mock_search_jobs, store=InMemoryStore())
    res = run_scout(g, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    b = res["brief"]
    assert b["hiring_outlook"]["rating"] in {"Favourable", "Competitive", "Hard to fill"} and b["insights"]
    assert any("narrative" in w.lower() for w in b["run_notes"]["warnings"])


def test_hallucinated_number_is_rejected_then_fallback():
    from talent_scout.schemas import LLMBrief, LLMInsight

    class Liar(MockModel):
        def with_structured_output(self, schema, **kw):
            if schema.__name__ == "LLMBrief":
                class R:
                    def invoke(self, m):
                        return LLMBrief(summary="Median pay is INR 9,999,999.", insights=[LLMInsight(fact_id="F1", statement="ok")],
                                        suggested_title="X", outlook="Competitive", outlook_reason="because")
                return R()
            return super().with_structured_output(schema, **kw)

    g = build_graph(models=Models(primary=Liar()), jobs_tool=mock_search_jobs, store=InMemoryStore())
    res = run_scout(g, {"role": "Data Analyst", "location": "Bangalore"}, no_pause)
    assert "9,999,999" not in res["brief_markdown"]


# ======================================================================= long-term memory (stretch)
def test_currency_preference_remembered_across_runs():
    store = InMemoryStore()
    g1 = build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=store)
    run_scout(g1, {"role": "Data Analyst", "location": "Bangalore", "currency": "INR"}, no_pause, user_id="asha")
    assert store.get(("users", "asha"), "prefs").value["currency"] == "INR"

    g2 = build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=store)   # fresh graph + thread
    res = run_scout(g2, {"role": "Data Analyst", "location": "Pune"}, no_pause, user_id="asha")
    assert res["request"]["currency"] == "INR"
    assert any("remembered" in a for a in res["brief"]["run_notes"]["assumptions"])
    other = run_scout(g2, {"role": "Data Analyst", "location": "Pune"}, no_pause, user_id="someone-else")
    assert other["request"]["currency"] is None


def test_store_persists_to_disk(tmp_path):
    from talent_scout.memory import load_store, save_store
    s = InMemoryStore()
    s.put(("users", "a"), "prefs", {"currency": "GBP"})
    path = str(tmp_path / "m.json")
    save_store(s, path)
    assert load_store(path).get(("users", "a"), "prefs").value == {"currency": "GBP"}
    (tmp_path / "bad.json").write_text("{not json")
    assert load_store(str(tmp_path / "bad.json")).get(("users", "a"), "prefs") is None   # corrupt file is harmless


def test_outlook_is_always_one_of_the_three_allowed_values(graph):
    for req in ({"role": "Data Analyst", "location": "Bangalore"}, {"role": "Quantum Sommelier", "location": "Austin"},
                {"role": "Data Analyst", "location": "Flakyville"}):
        res = run_scout(graph, req, no_pause)
        o = res["brief"]["hiring_outlook"]
        assert o["rating"] in {"Favourable", "Competitive", "Hard to fill"} and o["reason"] and o["confidence"] in {"High", "Medium", "Low"}
