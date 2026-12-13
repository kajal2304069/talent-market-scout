"""Offline stand-ins: a rule-based fake chat model and a synthetic jobs tool.

Purpose: run the full graph without API keys (tests, CI, demos). The data is SYNTHETIC - never present
mock output as real market data. Real runs use the actual LLM and the Adzuna tool.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool

from . import analysis as A
from .llm import Models
from .schemas import (BatchSkills, BroadenSuggestion, ClarityAssessment, LLMBrief, LLMInsight, PostingSkills,
                      SearchPlan)

AMBIGUOUS_ROLES = {"engineer", "developer", "manager", "analyst", "consultant", "specialist", "associate",
                   "executive", "assistant", "scientist", "officer"}
AMBIGUOUS_LOCS = {"texas", "california", "florida", "new york", "india", "usa", "us", "uk", "united states",
                  "karnataka", "maharashtra", "england"}
VAGUE = {"any", "anything", "whatever", "idk", "not sure", "dont know", "don't know", "either", "all", ""}
COUNTRY_HINTS = {"in": ["bangalore", "bengaluru", "mumbai", "delhi", "hyderabad", "pune", "chennai", "india"],
                 "gb": ["london", "manchester", "uk", "england", "leeds"],
                 "us": ["texas", "austin", "dallas", "houston", "new york", "california", "seattle", "usa", "us"],
                 "au": ["sydney", "melbourne", "australia"], "sg": ["singapore"]}
_LEXICON = ["SQL", "Python", "Excel", "Tableau", "Power BI", "PostgreSQL", "Postgres", "R", "AWS", "Azure", "Docker",
            "Kubernetes", "K8s", "JavaScript", "TypeScript", "React", "Node.js", "Java", "Git", "CI/CD", "REST APIs",
            "AutoCAD", "SolidWorks", "MATLAB", "Revit", "Statistics", "Communication", "Stakeholder management",
            "Machine Learning", "Spark", "Looker", "ETL", "Agile", "Jira", "Project management", "Data modeling",
            "Pandas", "Go", "Golang", "C++", "Linux", "Terraform"]


def _tag(text: str, name: str) -> Any:
    m = re.search(rf"<{name}>(.*?)</{name}>", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return m.group(1)  # plain-text tag such as <role>


def _last_human(messages: list[BaseMessage]) -> str:
    texts = [m.content for m in messages if m.type == "human"]
    return texts[0] if texts else ""


def _country_for(loc: str) -> str:
    loc = loc.lower()
    for c, hints in COUNTRY_HINTS.items():
        if any(h in loc for h in hints):
            return c
    return "us"


class _Structured:
    def __init__(self, schema):
        self.schema = schema

    def invoke(self, messages):
        text = "\n".join(str(m.content) for m in messages if m.type in ("human", "system"))
        human = _last_human(messages)
        fn = getattr(self, f"_{self.schema.__name__}")
        return fn(human, text)

    # ---- ClarityAssessment -------------------------------------------------------------------
    def _ClarityAssessment(self, human: str, text: str):
        req, qa = _tag(human, "request"), _tag(human, "answers") or []
        qs = []
        answered = " ".join(x["question"] for x in qa if x["answer"].strip().lower() not in VAGUE)
        role_ok = ("kind of" in answered) or ("role" in answered)
        loc_ok = "location" in answered or "city" in answered
        if req["role"].lower() in AMBIGUOUS_ROLES and not role_ok:
            qs.append(f"Which kind of {req['role'].lower()} (e.g. software, civil, mechanical, data)?")
        if req["location"].lower() in AMBIGUOUS_LOCS and not loc_ok:
            qs.append(f"For {req['location']}, should I search the whole region or one specific city? Which city/location?")
        return ClarityAssessment(is_clear=not qs, questions=qs, reason="ambiguous role/location" if qs else "clear")

    # ---- SearchPlan -----------------------------------------------------------------------------
    def _SearchPlan(self, human: str, text: str):
        req, qa = _tag(human, "request"), _tag(human, "answers") or []
        role, loc, notes = req["role"], req["location"], []
        for x in qa:
            a = x["answer"].strip()
            if a.lower() in VAGUE:
                notes.append(f"Answer to '{x['question']}' was vague; assumed the most common interpretation.")
                if "kind of" in x["question"]:
                    role = "Software Engineer" if role.lower() == "engineer" else role
                continue
            if "kind of" in x["question"] or "role" in x["question"]:
                role = a if len(a.split()) > 1 or role.lower() not in a.lower() else a
                if role.lower() in AMBIGUOUS_ROLES:
                    role = f"{a} {req['role']}"
            if "location" in x["question"] or "city" in x["question"]:
                loc = a
        if req.get("seniority"):
            role = f"{req['seniority']} {role}"
        variants = [role]
        base = role.replace("Senior ", "").replace("Junior ", "")
        if base != role:
            variants.append(base)
        if "engineer" in role.lower() and "software" in role.lower():
            variants += ["Software Developer"]
        if "analyst" in role.lower() and "data" in role.lower():
            variants += ["Business Data Analyst"]
        return SearchPlan(title_variants=variants, location=loc, country=_country_for(loc), max_days_old=30,
                          target_postings=100, assumptions=notes, rationale="mock plan")

    def _BroadenSuggestion(self, human: str, text: str):
        plan = _tag(human, "plan")
        base = plan["title_variants"][0].split()[-1]
        return BroadenSuggestion(extra_title_variants=[f"{base} Associate", f"{base} Specialist"], reasoning="mock")

    # ---- BatchSkills ------------------------------------------------------------------------------
    def _BatchSkills(self, human: str, text: str):
        role = re.search(r'for the role "(.*?)"', text).group(1).lower()
        role_tokens = A.title_tokens(role)
        items = []
        for p in _tag(human, "postings"):
            desc = p["description"]
            found = [s for s in _LEXICON if re.search(rf"(?<![A-Za-z]){re.escape(s)}(?![A-Za-z+#])", desc, re.I)]
            relevant = bool(role_tokens & A.title_tokens(p["title"])) or not role_tokens
            items.append(PostingSkills(id=p["id"], relevant=relevant, skills=found[:15]))
        return BatchSkills(items=items)

    # ---- LLMBrief ----------------------------------------------------------------------------------
    def _LLMBrief(self, human: str, text: str):
        facts = _tag(human, "facts")
        titles = _tag(human, "common_titles") or []
        role, loc = _tag(human, "role"), _tag(human, "location")
        text_of = {f["id"]: f["fact"] for f in facts}
        chosen = [f["id"] for f in facts][:8]
        pay = next((f for f in facts if "Median annual pay" in f["fact"]), None)
        n = facts[0]["postings_behind_it"]
        emp = next((f for f in facts if "Top hiring" in f["fact"]), None)
        share = re.search(r"top 3 account for (\d+)%", emp["fact"]) if emp else None
        top3 = int(share.group(1)) if share else 0
        if n >= 100 and top3 < 30:
            rating, why = "Competitive", f"{n} postings from many employers (top 3 hold {top3}%): many firms chase the same profile."
        elif n >= 100:
            rating, why = "Hard to fill", f"Demand is concentrated: the top 3 employers hold {top3}% of {n} postings."
        elif n >= 30:
            rating, why = "Competitive", f"{n} postings suggest steady demand."
        else:
            rating, why = "Favourable", f"Only {n} postings were found, so demand looks limited; evidence is thin."
        return LLMBrief(
            summary=f"{role} in {loc}: {text_of[chosen[0]]} Pay and skill findings are listed below.",
            insights=[LLMInsight(fact_id=i, statement=text_of[i]) for i in chosen],
            suggested_title=(titles[0]["title"] if titles else role), outlook=rating, outlook_reason=why)


class _ToolBound:
    """Scripted tool-calling behaviour: one search per variant, then keep paging full pages until the target."""

    def __init__(self, tools):
        self.tools = tools

    def invoke(self, messages):
        plan = _tag(_last_human(messages), "plan")
        rounds = sum(1 for m in messages if isinstance(m, AIMessage))
        tms = [m for m in messages if isinstance(m, ToolMessage)]
        if rounds == 0:
            calls = [{"name": "search_jobs", "id": uuid.uuid4().hex[:8], "args": {
                "what": v, "where": plan["location"], "country": plan["country"], "page": 1,
                "max_days_old": plan["max_days_old"], "title_only": plan["title_only"],
                "distance_km": plan.get("distance_km")}} for v in plan["title_variants"]]
            return AIMessage(content="", tool_calls=calls)
        # later rounds: keep paging every variant whose last page was full, until the target is reached
        ai_msgs = [m for m in messages if isinstance(m, AIMessage)]
        last = ai_msgs[-1].tool_calls if ai_msgs else []
        results = tms[-len(last):] if last else []
        summaries = [json.loads(m.content) for m in results]
        if summaries and max(x.get("total_unique", 0) for x in summaries) >= plan["target_postings"]:
            return AIMessage(content="Target reached.")
        calls = []
        for call, summ in zip(last, summaries):
            if summ.get("ok") and summ.get("returned", 0) >= 50:
                calls.append({"name": "search_jobs", "id": uuid.uuid4().hex[:8],
                              "args": {**call["args"], "page": call["args"].get("page", 1) + 1}})
        if calls and rounds < 10:
            return AIMessage(content="", tool_calls=calls)
        return AIMessage(content="Collection complete.")


class MockModel:
    def with_structured_output(self, schema, **kw):
        return _Structured(schema)

    def bind_tools(self, tools, **kw):
        return _ToolBound(tools)


def mock_models() -> Models:
    return Models(primary=MockModel())


# ============================================================================== synthetic jobs API
_FAMILIES = {
    "data analyst": (["SQL", "Excel", "Tableau", "Power BI", "Python", "Postgres", "PostgreSQL", "Statistics",
                      "Looker", "Communication", "Stakeholder management"], 240),
    "software": (["Python", "Java", "JavaScript", "TypeScript", "React", "Node.js", "AWS", "Docker", "Kubernetes",
                  "K8s", "Git", "CI/CD", "REST APIs", "PostgreSQL", "Postgres"], 520),
    "mechanical": (["AutoCAD", "SolidWorks", "MATLAB", "Project management", "Communication", "Statistics"], 140),
    "civil": (["AutoCAD", "Revit", "Project management", "Communication", "Statistics"], 110),
    "default": (["Communication", "Excel", "Project management", "Agile", "Jira"], 60),
}
_COMPANIES = ["Acme Analytics", "Globex Corp", "Initech Ltd", "Umbrella Inc", "Stark Industries", "Wayne Enterprises",
              "Hooli", "Pied Piper", "Soylent Co", "Vandelay Industries", "Cyberdyne Systems", "Tyrell Corp",
              "Massive Dynamics", "Oscorp", "Wonka Industries", "Gringotts Pvt Ltd", "Dunder Mifflin", "Aperture Labs",
              "Black Mesa", "Weyland LLC", "Nakatomi Trading", "Monsters Inc", "Prestige Worldwide", "Sterling Cooper"]
_NICHE = {"quantum", "blockchain", "sommelier", "falconer", "beekeeper"}
_BASE_PAY = {"in": (700_000, 2_400_000), "us": (62_000, 150_000), "gb": (32_000, 85_000), "au": (70_000, 140_000)}


def _family(what: str):
    w = what.lower()
    for k, v in _FAMILIES.items():
        if k in w or (k == "software" and ("developer" in w or "software" in w)):
            return v
    return _FAMILIES["default"]


@tool
def mock_search_jobs(what: str, where: str = "", country: str = "us", page: int = 1, max_days_old: int = 30,
                     results_per_page: int = 50, title_only: bool = True, distance_km: Optional[int] = None) -> str:
    """Search job postings (synthetic offline data). Same arguments and output as the real search_jobs tool."""
    skills, base_total = _family(what)
    niche = any(n in what.lower() for n in _NICHE)
    if niche:
        total = 3 if (title_only and max_days_old <= 30) else 4 if max_days_old <= 60 else 6
    else:
        total = int(base_total * (1.0 if max_days_old >= 30 else 0.6))
    # fail injection for tests: location "Flakyville" -> API error
    if "flakyville" in where.lower():
        return json.dumps({"ok": False, "error": "gave up after 4 attempts (HTTP 429)"})
    start, end = (page - 1) * results_per_page, min(page * results_per_page, total)
    lo, hi = _BASE_PAY.get(country, (50_000, 120_000))
    today = date.today()
    results = []
    for i in range(start, max(end, start)):
        r = random.Random(f"{what.lower()}|{where.lower()}|{i}")
        title = what.title() if r.random() < 0.7 else r.choice(["Senior ", "Junior ", "Lead "]) + what.title()
        company = r.choice(_COMPANIES[: 8 + (i % 17)])
        picked = r.sample(skills, k=min(len(skills), r.randint(3, 7)))
        desc = (f"We are hiring a {title}. You will work with {', '.join(picked)}. "
                f"Requirements: experience with {picked[0]} and {picked[-1]}. " + "Great team. " * 5)
        salary_min = salary_max = None
        roll = r.random()
        predicted = False
        if roll < 0.50:
            mid = r.uniform(lo, hi)
            salary_min, salary_max = round(mid * 0.9, -2), round(mid * 1.1, -2)
        elif roll < 0.62:
            predicted = True
            mid = r.uniform(lo, hi)
            salary_min, salary_max = round(mid * 0.9, -2), round(mid * 1.1, -2)
        elif roll < 0.65:  # hourly figure in the description (edge case)
            rate = round(r.uniform(18, 45), 0)
            salary_min = salary_max = rate
            desc += " Pay: per hour."
        if roll > 0.985:
            salary_min = salary_max = hi * 40  # garbage outlier
        age = int(r.random() * min(max_days_old, 60))
        loc = (where.split(",")[0] or "Remote") + ("" if r.random() < 0.85 else " (Hybrid)")
        company_out = "" if r.random() < 0.03 else company
        job = {"id": "mock-" + hashlib.md5(f"{what.lower()}|{where.lower()}|{i}".encode()).hexdigest()[:10],
               "title": title, "company": company_out,
               "location": loc, "description": desc, "created": (today - timedelta(days=age)).isoformat(),
               "salary_min": salary_min, "salary_max": salary_max, "salary_predicted": predicted,
               "contract_time": "full_time", "url": f"https://example.invalid/job/{i}"}
        results.append(job)
        if i % 11 == 0 and i > 0:  # re-post of the same job under a new id (dedupe test)
            results.append({**job, "id": job["id"] + "-repost"})
    return json.dumps({"ok": True, "count": total, "results": results[: results_per_page + 6]})
