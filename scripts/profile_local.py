"""Measure local optimization overhead without issuing API calls."""
import json
import statistics
import time
from pathlib import Path

from token_goblin.engine import load_cases
from token_goblin.optimize import prompts


def main():
    cases = load_cases()
    samples = []
    for _ in range(100):
        started = time.perf_counter()
        for case in cases:
            prompts(case)
        samples.append((time.perf_counter() - started) * 1000)
    ordered = sorted(samples)
    report = {"measurement": "Local prompt construction, 20 bundled cases per iteration",
              "iterations": len(samples), "median_ms_per_dataset": round(statistics.median(samples), 3),
              "p95_ms_per_dataset": round(ordered[94], 3), "inference_calls": 0}
    path = Path(__file__).resolve().parents[1] / "benchmarks/local-performance.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
