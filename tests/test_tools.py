import json
from unittest import mock

import requests

from talent_scout import tools


class R:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._b, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._b

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


ENV = {"ADZUNA_APP_ID": "id", "ADZUNA_APP_KEY": "key"}
OK = {"count": 7, "results": [{"id": 1, "title": "Data <strong>Analyst</strong>", "company": {"display_name": "Acme"},
                                "location": {"display_name": "Pune"}, "description": "d", "created": "2026-12-01T00:00:00Z",
                                "salary_min": 10, "salary_max": 20, "salary_is_predicted": "1", "redirect_url": "u"}]}


def test_missing_credentials_returns_error_not_exception():
    with mock.patch.dict("os.environ", {"ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": ""}):
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "in"}))
    assert out["ok"] is False and "ADZUNA" in out["error"]


def test_success_is_normalised():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", return_value=R(200, OK)):
        out = json.loads(tools.search_jobs.invoke({"what": "data analyst", "country": "in"}))
    r = out["results"][0]
    assert out["ok"] and out["count"] == 7 and r["title"] == "Data Analyst" and r["company"] == "Acme"
    assert r["salary_predicted"] is True and r["id"] == "1"


def test_retries_rate_limit_then_succeeds():
    seq = [R(429, headers={"Retry-After": "0"}), R(503), R(200, OK)]
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", side_effect=seq) as g, \
            mock.patch("time.sleep"):
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "us"}))
    assert out["ok"] and g.call_count == 3


def test_gives_up_after_repeated_failures():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", return_value=R(429)), \
            mock.patch("time.sleep"):
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "us"}))
    assert out["ok"] is False and "gave up" in out["error"]


def test_timeout_is_retried_and_reported():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", side_effect=requests.Timeout()), \
            mock.patch("time.sleep"):
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "us"}))
    assert out["ok"] is False and "Timeout" in out["error"]


def test_bad_credentials_not_retried():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", return_value=R(401)) as g:
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "us"}))
    assert out["ok"] is False and "credentials" in out["error"] and g.call_count == 1


def test_page_past_end_is_empty_not_error():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", return_value=R(404)):
        out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "us", "page": 99}))
    assert out == {"ok": True, "count": 0, "results": []}


def test_unsupported_country():
    out = json.loads(tools.search_jobs.invoke({"what": "x", "country": "zz"}))
    assert out["ok"] is False


def test_title_only_uses_title_only_param():
    with mock.patch.dict("os.environ", ENV), mock.patch("requests.get", return_value=R(200, OK)) as g:
        tools.search_jobs.invoke({"what": "data analyst", "country": "in", "where": "Pune", "title_only": True,
                                  "distance_km": 20})
    p = g.call_args.kwargs["params"]
    assert p["title_only"] == "data analyst" and "what" not in p and p["where"] == "Pune" and p["distance"] == 20
