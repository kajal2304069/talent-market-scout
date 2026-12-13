"""The jobs API exposed as a LangChain tool the model can call.

Design notes
- Failures never raise into the graph: the tool returns {"ok": false, "error": ...} so the model
  (and the fetch node) can react - retry, switch variant, or stop.
- 429 / 5xx / timeouts are retried with exponential backoff, honouring Retry-After.
"""
from __future__ import annotations

import json
import time
from typing import Optional

import requests
from langchain_core.tools import tool

from .config import get_settings
from .schemas import SUPPORTED_COUNTRIES

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
_RETRY_STATUS = {429, 500, 502, 503, 504}


def _compact(r: dict) -> dict:
    """Flatten an Adzuna result into the fields we use."""
    return {
        "id": str(r.get("id", "")),
        "title": (r.get("title") or "").replace("<strong>", "").replace("</strong>", "").strip(),
        "company": ((r.get("company") or {}).get("display_name") or "").strip(),
        "location": ((r.get("location") or {}).get("display_name") or "").strip(),
        "description": (r.get("description") or "").strip(),
        "created": r.get("created"),
        "salary_min": r.get("salary_min"),
        "salary_max": r.get("salary_max"),
        "salary_predicted": str(r.get("salary_is_predicted", "0")) == "1",
        "contract_time": r.get("contract_time"),
        "url": r.get("redirect_url"),
    }


def adzuna_request(params: dict, country: str, page: int, *, attempts: int = 4, timeout: int = 20,
                   sleep=None) -> dict:
    sleep = sleep or time.sleep  # resolved at call time so tests can patch it
    s = get_settings()
    if not (s.adzuna_app_id and s.adzuna_app_key):
        return {"ok": False, "error": "ADZUNA_APP_ID / ADZUNA_APP_KEY are not set (see .env.example)."}
    q = {"app_id": s.adzuna_app_id, "app_key": s.adzuna_app_key, "content-type": "application/json", **params}
    last = "unknown error"
    for i in range(attempts):
        try:
            resp = requests.get(ADZUNA_URL.format(country=country, page=page), params=q, timeout=timeout)
            if resp.status_code in _RETRY_STATUS:
                last = f"HTTP {resp.status_code}"
                wait = float(resp.headers.get("Retry-After", 0) or 0) or 2 ** i
                sleep(min(wait, 20))
                continue
            if resp.status_code in (401, 403):
                return {"ok": False, "error": f"Adzuna rejected the credentials (HTTP {resp.status_code})."}
            if resp.status_code == 404:
                return {"ok": True, "count": 0, "results": []}  # page beyond last page
            resp.raise_for_status()
            data = resp.json()
            return {"ok": True, "count": int(data.get("count", 0)),
                    "results": [_compact(r) for r in data.get("results", [])]}
        except (requests.Timeout, requests.ConnectionError) as e:
            last = f"{type(e).__name__}"
            sleep(2 ** i)
        except (requests.RequestException, ValueError) as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": False, "error": f"gave up after {attempts} attempts ({last})"}


@tool
def search_jobs(what: str, where: str = "", country: str = "us", page: int = 1, max_days_old: int = 30,
                results_per_page: int = 50, title_only: bool = True, distance_km: Optional[int] = None) -> str:
    """Search real job postings from the Adzuna API.

    Args:
        what: job title or keywords, e.g. "data analyst".
        where: city or region, e.g. "Bangalore" or "Austin, Texas". Empty = whole country.
        country: two-letter Adzuna country code (in, us, gb, au, ca, de, fr, sg, ...).
        page: 1-based page number; call again with page+1 to get more results for the same query.
        max_days_old: only postings created within this many days.
        results_per_page: 1-50.
        title_only: True = match words in the job title only; False = also match the description.
        distance_km: search radius around `where`.

    Returns a JSON string: {"ok", "count" (total matching ads), "results": [postings]} or {"ok": false, "error"}.
    """
    country = (country or "").lower()
    if country not in SUPPORTED_COUNTRIES:
        return json.dumps({"ok": False, "error": f"unsupported country '{country}'"})
    params: dict = {"what": what, "results_per_page": max(1, min(int(results_per_page), 50)),
                    "max_days_old": int(max_days_old), "sort_by": "date"}
    if title_only:
        params["title_only"] = what
        params.pop("what")
    if where:
        params["where"] = where
    if distance_km:
        params["distance"] = int(distance_km)
    return json.dumps(adzuna_request(params, country, max(1, int(page))))
