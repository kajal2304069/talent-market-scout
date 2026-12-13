"""Command-line interface.

  python -m talent_scout.cli "Data Analyst" "Bangalore"
  python -m talent_scout.cli "Engineer" "Texas" --approve-plan
  python -m talent_scout.cli "Data Analyst" "Bangalore" --mock      # offline, synthetic data
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import get_settings
from .graph import build_graph
from .memory import load_store, save_store
from .runner import run_scout, write_outputs


def interactive_handler(payload: dict):
    if payload["type"] == "clarify":
        print(f"\n--- The agent needs a bit more detail (round {payload['round']}) ---")
        answers = []
        for q in payload["questions"]:
            answers.append(input(f"  ? {q}\n    > ").strip())
        return answers
    if payload["type"] == "approve_plan":
        plan = payload["plan"]
        print("\n--- Proposed search plan ---")
        print(json.dumps({k: plan[k] for k in ("title_variants", "location", "country", "max_days_old",
                                                "target_postings")}, indent=2))
        ans = input("  Press Enter to approve, or type new title variants (comma separated)\n    > ").strip()
        return {"edits": {"title_variants": ans}} if ans else True
    raise ValueError(payload)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Talent Market Scout Agent")
    ap.add_argument("role")
    ap.add_argument("location")
    ap.add_argument("--seniority")
    ap.add_argument("--work-mode", choices=["remote", "onsite", "hybrid"])
    ap.add_argument("--currency")
    ap.add_argument("--user-id", default="default")
    ap.add_argument("--approve-plan", action="store_true", help="pause to approve/edit the search plan")
    ap.add_argument("--mock", action="store_true", help="offline mode with synthetic data (no API keys)")
    ap.add_argument("--out", help="directory to write brief.json / brief.md / questions.json")
    ap.add_argument("--answers", nargs="*", help="non-interactive answers for clarifying questions, in order")
    args = ap.parse_args(argv)

    s = get_settings()
    store = load_store(s.memory_path)
    if args.mock:
        from .mock import mock_models, mock_search_jobs
        graph = build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=store)
        print("[mock mode] synthetic data: do not use these numbers as real market data", file=sys.stderr)
    else:
        graph = build_graph(store=store)

    scripted = list(args.answers or [])

    def handler(payload):
        if scripted and payload["type"] == "clarify":
            return [scripted.pop(0) for _ in payload["questions"] if scripted] or [""]
        return interactive_handler(payload)

    if not args.mock:
        from .preflight import preflight
        problems = [p for p in preflight() if not p.startswith("(non-blocking)")]
        if problems:
            print("Cannot start:\n  - " + "\n  - ".join(problems) +
                  "\nRun `python scripts/check_setup.py` for details, or use --mock.", file=sys.stderr)
            return 2

    request = {"role": args.role, "location": args.location, "seniority": args.seniority,
               "work_mode": args.work_mode, "currency": args.currency}
    result = run_scout(graph, request, handler, user_id=args.user_id, approve_plan=args.approve_plan)
    save_store(store, s.memory_path)
    print("\n" + result["brief_markdown"])
    if args.out:
        for p in write_outputs(result, args.out):
            print(f"wrote {p}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
