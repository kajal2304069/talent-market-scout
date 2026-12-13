"""Deterministic analysis helpers.

The LLM extracts *skills* from text (fuzzy work). Everything numeric - counts, recency, pay
statistics, skill tallies - is computed here so each figure in the brief traces to postings.
"""
from __future__ import annotations

import hashlib
import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from typing import Iterable, Optional

# ----------------------------------------------------------------------------- dedupe / relevance
_STOP = {"and", "or", "the", "of", "for", "a", "an", "in", "at", "to", "with"}
_TOKEN = re.compile(r"[a-z0-9+#.]+")


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def dedupe_key(p: dict) -> str:
    """Same title + employer + location + description fingerprint => same job re-posted under a new id.

    The description fingerprint matters: an employer can legitimately advertise several distinct openings
    with the same title in the same city; those have different descriptions and must NOT be merged.
    Trade-off (documented in the write-up): a re-post whose text was edited will be counted twice.
    """
    title, company, loc = _norm_text(p.get("title", "")), _norm_text(p.get("company", "")), _norm_text(p.get("location", ""))
    fp = hashlib.md5(_norm_text(p.get("description", ""))[:300].encode()).hexdigest()[:10]
    return f"{title}|{company}|{loc}|{fp}"


def merge_postings(existing: list[dict], new: Iterable[dict]) -> tuple[list[dict], int]:
    """Add `new` to `existing`, skipping duplicates by id or content key. Returns (pool, n_dupes)."""
    seen_ids = {p["id"] for p in existing}
    seen_keys = {dedupe_key(p) for p in existing}
    pool, dupes = list(existing), 0
    for p in new:
        if not p.get("id") or not p.get("title"):
            continue
        k = dedupe_key(p)
        if p["id"] in seen_ids or k in seen_keys:
            dupes += 1
            continue
        seen_ids.add(p["id"])
        seen_keys.add(k)
        pool.append(p)
    return pool, dupes


def _stem(tok: str) -> str:
    return tok[:-1] if len(tok) > 3 and tok.endswith("s") else tok


def title_tokens(title: str) -> set[str]:
    return {_stem(t) for t in _TOKEN.findall((title or "").lower()) if t not in _STOP}


def title_matches(title: str, variants: Iterable[str]) -> bool:
    """True if every meaningful token of any variant appears in the posting title."""
    tt = title_tokens(title)
    for v in variants:
        vt = title_tokens(v)
        if vt and vt <= tt:
            return True
    return False


# ----------------------------------------------------------------------------- salary
HOURS_PER_YEAR, DAYS_PER_YEAR, MONTHS = 2080, 260, 12

_HOURLY = re.compile(r"\b(per hour|an hour|/\s*hr|/\s*hour|hourly|p\.?h\.?)\b", re.I)
_MONTHLY = re.compile(r"\b(per month|a month|/\s*month|monthly|pm)\b", re.I)
_DAILY = re.compile(r"\b(per day|a day|/\s*day|daily|day rate)\b", re.I)


def detect_period(posting: dict, value: float) -> str:
    """Return 'hour' | 'day' | 'month' | 'year'.

    Text hints win. Without hints, tiny numbers (<500) are almost certainly hourly rates.
    Everything else is treated as annual (Adzuna normalises to annual).
    """
    text = f"{posting.get('title', '')} {posting.get('description', '')}"
    if _HOURLY.search(text):
        return "hour"
    if _DAILY.search(text):
        return "day"
    if _MONTHLY.search(text) and value < 100_000:
        return "month"
    if value < 500:
        return "hour"
    return "year"


def annual_salary(posting: dict) -> Optional[float]:
    """Annualised midpoint of a *disclosed* salary, or None. Predicted salaries are excluded."""
    if posting.get("salary_predicted"):
        return None
    lo, hi = posting.get("salary_min"), posting.get("salary_max")
    vals = [v for v in (lo, hi) if isinstance(v, (int, float)) and v > 0]
    if not vals:
        return None
    mid = sum(vals) / len(vals)
    factor = {"hour": HOURS_PER_YEAR, "day": DAYS_PER_YEAR, "month": MONTHS, "year": 1}[detect_period(posting, mid)]
    return mid * factor


def percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        raise ValueError("empty")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def salary_stats(postings: list[dict], currency: str) -> dict:
    """Median / IQR of annualised disclosed pay, with outlier fences and disclosure share."""
    n_total = len(postings)
    raw = [(p["id"], annual_salary(p)) for p in postings]
    raw = [(i, v) for i, v in raw if v is not None]
    out = {"currency": currency, "period": "year", "n_postings": n_total, "n_disclosing": len(raw),
           "disclosure_share": round(len(raw) / n_total, 3) if n_total else 0.0,
           "n_outliers_dropped": 0, "median": None, "p25": None, "p75": None, "min": None, "max": None}
    if len(raw) < 3:
        out["n_used"] = len(raw)
        if raw:
            vals = sorted(v for _, v in raw)
            out.update(median=round(statistics.median(vals)), p25=round(vals[0]), p75=round(vals[-1]),
                       min=round(vals[0]), max=round(vals[-1]))
        return out
    vals = sorted(v for _, v in raw)
    q1, q3 = percentile(vals, 0.25), percentile(vals, 0.75)
    iqr = q3 - q1
    lo_f, hi_f = q1 - 3 * iqr, q3 + 3 * iqr  # generous fences: only kill obvious data errors
    kept = [v for v in vals if lo_f <= v <= hi_f]
    out["n_outliers_dropped"] = len(vals) - len(kept)
    kept = kept or vals
    out.update(n_used=len(kept), median=round(statistics.median(kept)),
               p25=round(percentile(kept, 0.25)), p75=round(percentile(kept, 0.75)),
               min=round(kept[0]), max=round(kept[-1]))
    return out


# ----------------------------------------------------------------------------- skills
# canonical display name -> spellings that must merge with it (all compared in normalised form)
SKILL_ALIASES: dict[str, list[str]] = {
    "PostgreSQL": ["postgres", "postgresql", "psql", "postgre sql"],
    "SQL": ["sql", "structured query language"],
    "MySQL": ["mysql", "my sql"],
    "MongoDB": ["mongo", "mongodb", "mongo db"],
    "JavaScript": ["javascript", "js", "java script", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "Node.js": ["node", "nodejs", "node js"],
    "React": ["react", "reactjs", "react js"],
    "Python": ["python", "python3", "python 3"],
    "Go": ["go", "golang"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", "c sharp"],
    "Kubernetes": ["kubernetes", "k8s", "kube"],
    "Docker": ["docker", "docker containers", "containerization"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Excel": ["excel", "ms excel", "microsoft excel", "advanced excel"],
    "Power BI": ["power bi", "powerbi", "microsoft power bi"],
    "Tableau": ["tableau", "tableau desktop"],
    "scikit-learn": ["scikit learn", "sklearn", "scikitlearn"],
    "Machine Learning": ["machine learning", "ml"],
    "TensorFlow": ["tensorflow", "tensor flow"],
    "CI/CD": ["ci cd", "cicd", "continuous integration", "continuous delivery"],
    "AutoCAD": ["autocad", "auto cad"],
    "SolidWorks": ["solidworks", "solid works"],
    "REST APIs": ["rest", "rest api", "rest apis", "restful apis", "restful api"],
    "Git": ["git", "github", "version control"],
    "Spark": ["spark", "apache spark", "pyspark"],
    "R": ["r", "r programming"],
}


def _skill_key(s: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", (s or "").lower()).strip()


_ALIAS_LOOKUP = {_skill_key(a): canon for canon, aliases in SKILL_ALIASES.items() for a in aliases + [canon]}


def canonical_skill(raw: str) -> Optional[str]:
    key = _skill_key(raw)
    if not key or len(key) > 40:
        return None
    if key in _ALIAS_LOOKUP:
        return _ALIAS_LOOKUP[key]
    # keep unknown skills, but unify case/spacing so "Data  Modeling" == "data modeling"
    return " ".join(w if (w.isupper() and len(w) > 1) else w.capitalize() for w in raw.strip().split())


def tally_skills(batch_items: list[dict]) -> Counter:
    """Count each skill ONCE per posting (a posting that says 'SQL ... sql ... SQL' counts 1)."""
    counts: Counter = Counter()
    for item in batch_items:
        canon = {c for c in (canonical_skill(s) for s in item.get("skills", [])) if c}
        counts.update(canon)
    return counts


# ----------------------------------------------------------------------------- demand
def parse_date(s: Optional[str]) -> Optional[date]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").date()
        except ValueError:
            return None


def demand_stats(postings: list[dict], today: Optional[date] = None, top_n: int = 10) -> dict:
    today = today or datetime.now(timezone.utc).date()
    ages = []
    for p in postings:
        d = parse_date(p.get("created"))
        if d:
            ages.append(max((today - d).days, 0))
    emp = Counter(_employer_name(p.get("company", "")) for p in postings)
    emp.pop("", None)
    n = len(postings)
    top = emp.most_common(top_n)
    return {
        "n_postings": n,
        "n_with_date": len(ages),
        "median_age_days": statistics.median(ages) if ages else None,
        "share_last_7d": round(sum(a <= 7 for a in ages) / len(ages), 3) if ages else None,
        "share_last_14d": round(sum(a <= 14 for a in ages) / len(ages), 3) if ages else None,
        "share_last_30d": round(sum(a <= 30 for a in ages) / len(ages), 3) if ages else None,
        "n_employers": len(emp),
        "top_employers": [{"employer": e, "postings": c} for e, c in top],
        "top3_employer_share": round(sum(c for _, c in emp.most_common(3)) / n, 3) if n else 0.0,
    }


def _employer_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", (raw or "").strip())
    name = re.sub(r"[,.]?\s+(inc|llc|ltd|limited|pvt|private|corp|corporation|co)\.?$", "", name, flags=re.I)
    return name


def title_counts(postings: list[dict], top_n: int = 5) -> list[dict]:
    c = Counter(_norm_text(p.get("title", "")).title() for p in postings)
    return [{"title": t, "postings": n} for t, n in c.most_common(top_n)]


# ----------------------------------------------------------------------------- confidence
HIGH_MIN, MEDIUM_MIN = 30, 10


def confidence(n_evidence: int, *, n_analysed: int, retries_exhausted_thin: bool = False,
               wide_spread: bool = False) -> str:
    """Confidence tag for one insight.

    Thresholds (documented in README / write-up):
      High   >= 30 postings behind the finding
      Medium 10-29 postings
      Low    < 10 postings
    Downgrades (one level each): the whole sample is <30 postings, the search had to give up
    with too little data, or the finding is a spread-out statistic (pay IQR wider than the median).
    """
    level = 2 if n_evidence >= HIGH_MIN else 1 if n_evidence >= MEDIUM_MIN else 0
    if n_analysed < HIGH_MIN:
        level = min(level, 1)
    if retries_exhausted_thin:
        level = min(level, 1)
    if wide_spread:
        level -= 1
    return ["Low", "Medium", "High"][max(level, 0)]


# ----------------------------------------------------------------------------- merge + facts
def merge_batches(postings: list[dict], batch_results: list[dict], currency: str,
                  today: Optional[date] = None, top_skills: int = 12) -> dict:
    """Combine per-batch LLM output with the raw postings into one analysis dict."""
    by_id = {p["id"]: p for p in postings}
    items: dict[str, dict] = {}
    for b in batch_results:
        for it in b.get("items", []):
            if it.get("id") in by_id:  # ignore hallucinated ids; first answer wins
                items.setdefault(it["id"], it)
    judged_irrelevant = {i for i, it in items.items() if not it.get("relevant", True)}
    kept = [p for p in postings if p["id"] not in judged_irrelevant]
    kept_items = [items[p["id"]] for p in kept if p["id"] in items]
    skills = tally_skills(kept_items)
    n_with_skills = len(kept_items)
    return {
        "postings_analysed": kept,
        "n_analysed": len(kept),
        "n_dropped_irrelevant": len(judged_irrelevant),
        "n_without_llm_result": len(kept) - n_with_skills,
        "demand": demand_stats(kept, today),
        "salary": salary_stats(kept, currency),
        "skills": [{"skill": s, "postings": c, "share": round(c / max(n_with_skills, 1), 3)}
                   for s, c in skills.most_common(top_skills)],
        "n_skill_base": n_with_skills,
        "titles": title_counts(kept),
    }


def money(v: float | int | None, cur: str) -> str:
    return "n/a" if v is None else f"{cur} {int(round(v)):,}"


def build_facts(a: dict, *, role: str, location: str, api_total: int, retries_exhausted_thin: bool) -> list[dict]:
    """Every claim the brief may make, with the number of postings behind it."""
    d, s, n = a["demand"], a["salary"], a["n_analysed"]
    cur = s["currency"]
    facts: list[dict] = []

    def add(text: str, support: int, wide: bool = False):
        facts.append({"id": f"F{len(facts) + 1}", "text": text, "n_postings": support,
                      "confidence": confidence(support, n_analysed=n, retries_exhausted_thin=retries_exhausted_thin,
                                               wide_spread=wide)})

    add(f"{n} relevant, de-duplicated postings analysed for {role} in {location} "
        f"(the API reports about {api_total} matching ads in total).", n)
    if d["n_with_date"]:
        add(f"{round(d['share_last_14d'] * 100)}% of dated postings were published in the last 14 days; "
            f"median posting age is {d['median_age_days']:g} days.", d["n_with_date"])
    if d["top_employers"]:
        te = ", ".join(f"{e['employer']} ({e['postings']})" for e in d["top_employers"][:5])
        add(f"Top hiring employers: {te}. The top 3 account for {round(d['top3_employer_share'] * 100)}% of postings.", n)
    add(f"{round(s['disclosure_share'] * 100)}% of postings ({s['n_disclosing']} of {n}) disclose a real, "
        f"non-estimated salary.", n)
    if s["median"] is not None:
        wide = s["p25"] is not None and s["median"] and (s["p75"] - s["p25"]) > s["median"]
        add(f"Median annual pay is {money(s['median'], cur)}; the middle 50% earn {money(s['p25'], cur)} to "
            f"{money(s['p75'], cur)} (from {s.get('n_used', s['n_disclosing'])} postings with disclosed pay).",
            s.get("n_used", s["n_disclosing"]), wide=bool(wide))
    for sk in a["skills"][:8]:
        add(f"{sk['skill']} is requested in {sk['postings']} of {a['n_skill_base']} postings "
            f"({round(sk['share'] * 100)}%).", sk["postings"])
    return facts


# ----------------------------------------------------------------------------- number guard
_NUM = re.compile(r"(\d[\d,]*\.?\d*)\s*([kKmM]\b)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for raw, suf in _NUM.findall(text or ""):
        try:
            v = float(raw.replace(",", "").rstrip("."))
        except ValueError:
            continue
        out.append(v * (1_000 if suf and suf.lower() == "k" else 1_000_000 if suf and suf.lower() == "m" else 1))
    return out


def ungrounded_numbers(text: str, facts: list[dict], extra_allowed: Iterable[float] = ()) -> list[float]:
    """Numbers in `text` that appear in no fact (small counts like 'top 3' are tolerated)."""
    allowed = {v for f in facts for v in numbers_in(f["text"])} | {float(f["n_postings"]) for f in facts}
    allowed |= set(extra_allowed)
    bad = []
    for v in numbers_in(text):
        if v <= 5:
            continue
        if not any(abs(v - a) <= max(0.02 * abs(a), 0.51) for a in allowed):
            bad.append(v)
    return bad


# ----------------------------------------------------------------------------- outlook fallback
def rule_based_outlook(a: dict) -> tuple[str, str]:
    """Deterministic outlook used when the LLM narrative is unavailable. Always one of the three allowed values.

    Demand-side rule only (Adzuna has no supply data): many postings concentrated in a few employers = Hard to
    fill; a steady flow of postings = Competitive; a thin flow = Favourable (limited competition for talent).
    """
    n, top3 = a["n_analysed"], a["demand"].get("top3_employer_share", 0.0)
    if n == 0:
        return "Favourable", "No postings could be analysed, so this rating is a placeholder with no evidence behind it."
    if n >= 100 and top3 >= 0.40:
        return "Hard to fill", f"{n} postings with {round(top3 * 100)}% from just three employers: concentrated, heavy demand."
    if n >= 30:
        return "Competitive", f"{n} postings suggest a steady flow of employers competing for the same profile."
    return "Favourable", f"Only {n} postings were found, so competition for talent looks limited; the evidence is thin."
