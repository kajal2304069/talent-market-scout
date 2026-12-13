from datetime import date

from talent_scout import analysis as A


def P(**kw):
    base = {"id": "1", "title": "Data Analyst", "company": "Acme", "location": "Bangalore", "description": "x",
            "salary_min": None, "salary_max": None, "salary_predicted": False, "created": "2026-12-10"}
    return {**base, **kw}


# ---------------------------------------------------------------- dedupe
def test_repost_with_new_id_is_deduped():
    a = P(id="1", description="same text")
    b = P(id="2", description="same text")
    pool, dupes = A.merge_postings([], [a, b])
    assert len(pool) == 1 and dupes == 1


def test_distinct_openings_same_employer_are_kept():
    a = P(id="1", description="team A, SQL")
    b = P(id="2", description="team B, Tableau")
    pool, dupes = A.merge_postings([], [a, b])
    assert len(pool) == 2 and dupes == 0


def test_same_id_is_deduped_across_calls():
    pool, _ = A.merge_postings([], [P(id="1")])
    pool, dupes = A.merge_postings(pool, [P(id="1", description="changed")])
    assert len(pool) == 1 and dupes == 1


def test_postings_without_id_or_title_are_skipped():
    pool, _ = A.merge_postings([], [P(id=""), P(id="2", title="")])
    assert pool == []


# ---------------------------------------------------------------- relevance
def test_title_matching():
    assert A.title_matches("Senior Data Analyst - BI", ["Data Analyst"])
    assert A.title_matches("Data Analysts", ["Data Analyst"])
    assert not A.title_matches("Data Engineer", ["Data Analyst"])
    assert A.title_matches("Software Development Engineer", ["Software Engineer", "Software Development Engineer"])


# ---------------------------------------------------------------- salary
def test_predicted_salary_is_excluded():
    assert A.annual_salary(P(salary_min=100, salary_max=200, salary_predicted=True)) is None


def test_annual_midpoint():
    assert A.annual_salary(P(salary_min=1_000_000, salary_max=1_400_000)) == 1_200_000


def test_hourly_from_text_and_from_magnitude():
    assert A.annual_salary(P(salary_min=30, salary_max=30, description="paid per hour")) == 30 * 2080
    assert A.annual_salary(P(salary_min=25, salary_max=35)) == 30 * 2080


def test_monthly_from_text():
    assert A.annual_salary(P(salary_min=5000, salary_max=5000, description="5000 per month")) == 60000


def test_missing_salary():
    assert A.annual_salary(P()) is None
    assert A.annual_salary(P(salary_min=0, salary_max=0)) is None


def test_salary_stats_median_iqr_disclosure_and_outliers():
    ps = [P(id=str(i), description=f"d{i}", salary_min=100_000 + i * 1000, salary_max=100_000 + i * 1000)
          for i in range(20)]
    ps.append(P(id="out", description="o", salary_min=90_000_000, salary_max=90_000_000))
    ps += [P(id=f"n{i}", description=f"n{i}") for i in range(9)]  # no pay
    s = A.salary_stats(ps, "INR")
    assert s["n_postings"] == 30 and s["n_disclosing"] == 21
    assert s["disclosure_share"] == 0.7
    assert s["n_outliers_dropped"] == 1
    assert 105_000 <= s["median"] <= 115_000 and s["p25"] < s["median"] < s["p75"]


def test_salary_stats_with_no_pay_does_not_crash():
    s = A.salary_stats([P()], "USD")
    assert s["median"] is None and s["n_disclosing"] == 0


# ---------------------------------------------------------------- skills
def test_spelling_variants_merge():
    assert A.canonical_skill("Postgres") == A.canonical_skill("PostgreSQL") == "PostgreSQL"
    assert A.canonical_skill("k8s") == "Kubernetes"
    assert A.canonical_skill("MS Excel") == "Excel"


def test_skill_counted_once_per_posting():
    items = [{"skills": ["SQL", "sql", "SQL", "Postgres", "PostgreSQL"]}, {"skills": ["SQL"]}]
    c = A.tally_skills(items)
    assert c["SQL"] == 2 and c["PostgreSQL"] == 1


# ---------------------------------------------------------------- demand
def test_demand_stats():
    ps = [P(id="1", created="2026-12-11", company="Acme Inc"), P(id="2", created="2026-11-20", company="Acme, Inc."),
          P(id="3", created="2026-12-12", company="Beta Ltd"), P(id="4", company="", created=None)]
    d = A.demand_stats(ps, today=date(2026, 12, 12))
    assert d["n_postings"] == 4 and d["n_with_date"] == 3
    assert d["top_employers"][0] == {"employer": "Acme", "postings": 2}
    assert d["share_last_7d"] == round(2 / 3, 3)


# ---------------------------------------------------------------- confidence
def test_confidence_thresholds():
    assert A.confidence(50, n_analysed=100) == "High"
    assert A.confidence(30, n_analysed=100) == "High"
    assert A.confidence(29, n_analysed=100) == "Medium"
    assert A.confidence(10, n_analysed=100) == "Medium"
    assert A.confidence(9, n_analysed=100) == "Low"


def test_confidence_downgrades():
    assert A.confidence(25, n_analysed=25) == "Medium"                       # small sample caps at Medium
    assert A.confidence(50, n_analysed=100, wide_spread=True) == "Medium"
    assert A.confidence(50, n_analysed=100, retries_exhausted_thin=True) == "Medium"
    assert A.confidence(3, n_analysed=100, wide_spread=True) == "Low"        # never below Low


# ---------------------------------------------------------------- number guard
def test_ungrounded_numbers_detected():
    facts = [{"text": "Median annual pay is INR 1,560,550.", "n_postings": 107}]
    assert A.ungrounded_numbers("Median pay is INR 1,560,550 from 107 postings", facts) == []
    assert A.ungrounded_numbers("Median pay is INR 1.56M", facts) == []          # rounding tolerance
    assert A.ungrounded_numbers("Pay is INR 2,000,000", facts) == [2_000_000]
    assert A.ungrounded_numbers("the top 3 employers", facts) == []              # small numbers tolerated
