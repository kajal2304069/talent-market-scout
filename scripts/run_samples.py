"""Generate the two required sample runs into samples/.

    python scripts/run_samples.py            # live: real LLM + Adzuna (needs .env keys)
    python scripts/run_samples.py --mock     # offline synthetic data (for CI / demos only)

Sample 1: a clear request that goes straight through.
Sample 2: an ambiguous request that triggers the clarifying pause; answers are scripted here so the run is
reproducible, but they go through the same interrupt() / Command(resume=...) path as a human's would.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langgraph.store.memory import InMemoryStore  # noqa: E402

from talent_scout.graph import build_graph  # noqa: E402
from talent_scout.runner import run_scout, write_outputs  # noqa: E402

RUNS = [
    ("01_clear_data_analyst_bangalore", {"role": "Data Analyst", "location": "Bangalore"}, None),
    ("02_ambiguous_engineer_texas", {"role": "Engineer", "location": "Texas"},
     ["Software engineer", "Austin"]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--out", default="samples")
    args = ap.parse_args()

    store = InMemoryStore()  # fresh memory so samples do not depend on earlier runs
    if args.mock:
        from talent_scout.mock import mock_models, mock_search_jobs
        graph = build_graph(models=mock_models(), jobs_tool=mock_search_jobs, store=store)
    else:
        graph = build_graph(store=store)

    for name, request, answers in RUNS:
        queue = list(answers or [])

        def handler(payload, queue=queue):
            if payload["type"] != "clarify":
                return True
            print(f"  agent asked: {payload['questions']}")
            return [queue.pop(0) if queue else "" for _ in payload["questions"]]

        print(f"== {name}")
        result = run_scout(graph, request, handler, user_id=name)
        folder = os.path.join(args.out, name)
        for p in write_outputs(result, folder):
            print("  wrote", p)
        if args.mock:
            with open(os.path.join(folder, "README.txt"), "w") as f:
                f.write("GENERATED IN MOCK MODE: synthetic postings, NOT real market data.\n"
                        "Regenerate with live keys: python scripts/run_samples.py\n")


if __name__ == "__main__":
    main()
