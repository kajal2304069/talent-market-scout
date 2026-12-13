import json
import os
import sys
from pathlib import Path

import pytest
from langchain_core.tools import tool

os.environ.setdefault("SCOUT_IGNORE_DOTENV", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from talent_scout.config import get_settings  # noqa: E402
from talent_scout.graph import build_graph  # noqa: E402
from talent_scout.mock import mock_models, mock_search_jobs  # noqa: E402
from langgraph.store.memory import InMemoryStore  # noqa: E402


@pytest.fixture
def graph():
    return build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=InMemoryStore())


def make_bulk_tool(n_total: int, role: str = "Data Analyst", vary: bool = True):
    """A jobs tool that serves n_total unique postings, paginated.

    vary=True: every title variant yields different postings; vary=False: all variants see the same ones."""

    @tool
    def bulk_search_jobs(what: str, where: str = "", country: str = "us", page: int = 1, max_days_old: int = 30,
                         results_per_page: int = 50, title_only: bool = True, distance_km: int | None = None) -> str:
        """bulk test tool"""
        start, end = (page - 1) * results_per_page, min(page * results_per_page, n_total)
        res = [{"id": f"b{i}-{what if vary else ''}", "title": role, "company": f"Co{i % 40}", "location": where,
                "description": f"Job {i}: needs SQL and Python and Excel. unique-{i}-{what if vary else ''}", "created": "2026-12-01",
                "salary_min": 50000 + i * 10, "salary_max": 60000 + i * 10, "salary_predicted": False,
                "contract_time": "full_time", "url": None} for i in range(start, max(end, start))]
        return json.dumps({"ok": True, "count": n_total, "results": res})

    return bulk_search_jobs
