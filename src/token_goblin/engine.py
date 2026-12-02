"""Paired evaluation, with one source of truth for terminal and JSON reports."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from importlib.resources import files

from .optimize import prompts


@dataclass
class Case:
    id: str
    mode: str
    question: str
    instruction: str = "Answer accurately."
    context: str = ""
    labels: list[str] = field(default_factory=list)
    expected: str | None = None
    required: list[list[str]] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    keep: int = 2

    def __post_init__(self):
        if not all(isinstance(value, str) for value in (self.id, self.question, self.instruction, self.context)):
            raise ValueError("Case id, question, instruction and context must be strings.")
        if not isinstance(self.labels, list) or any(not isinstance(label, str) or not label for label in self.labels):
            raise ValueError("labels must be a list of nonempty strings")
        if not isinstance(self.required, list) or not isinstance(self.forbidden, list):
            raise ValueError("required and forbidden must be lists")
        if not isinstance(self.keep, int) or isinstance(self.keep, bool):
            raise ValueError("keep must be a positive integer")
        if self.mode not in {"compact", "context"} or not self.id or not self.question:
            raise ValueError("Each case needs id, question, and mode compact or context.")
        if self.mode == "compact" and (not self.labels or self.expected not in self.labels):
            raise ValueError("Compact cases need labels and an expected label.")
        if self.mode == "context" and (not self.context or not self.required):
            raise ValueError("Context cases need context and required fact alternatives.")
        if self.keep < 1:
            raise ValueError("keep must be positive")
        if any(not isinstance(group, list) or not group or any(not isinstance(s, str) or not s for s in group)
               for group in self.required):
            raise ValueError("required must be a list of nonempty lists of fact alternatives")


def load_cases(path=None) -> list[Case]:
    text = path.read_text(encoding="utf-8") if path else files("token_goblin").joinpath("data/cases.json").read_text()
    cases = [Case(**row) for row in json.loads(text)]
    if not cases:
        raise ValueError("The dataset must contain at least one case")
    if len({c.id for c in cases}) != len(cases):
        raise ValueError("Case IDs must be unique")
    return cases


def score(case: Case, result: dict) -> bool:
    if not result.get("complete") or result.get("error"):
        return False
    text = result["text"].lower()
    if case.mode == "compact":
        found = [label for label in case.labels if re.search(r"\b" + re.escape(label.lower()) + r"\b", text)]
        return found == [case.expected]
    return (all(any(alt.lower() in text for alt in group) for group in case.required)
            and not any(bad.lower() in text for bad in case.forbidden))


def compare(case: Case, provider, reverse: bool = False, scorer=None) -> dict:
    before, after, change = prompts(case)
    attempts = provider.store.reserve_pair(provider.name, provider.model)
    responses = {}
    order = [("optimized", after), ("baseline", before)] if reverse else [("baseline", before), ("optimized", after)]
    for attempt, (side, prompt) in zip(attempts, order):
        responses[side] = provider.call(prompt, attempt)
    judge = scorer or score
    for side in responses:
        responses[side]["correct"] = bool(judge(case, responses[side]))
    return {"id": case.id, "mode": case.mode, "change": change,
            "prompts": {"baseline": before, "optimized": after},
            "expected": case.expected, "required": case.required,
            "scorer": "custom callback" if scorer else ("label extraction" if case.mode == "compact" else "required substrings"),
            "order": [item[0] for item in order], **responses}


def token_total(response):
    counts = [response.get("input_tokens"), response.get("output_tokens")]
    return sum(counts) if all(isinstance(c, int) and not isinstance(c, bool) and c >= 0 for c in counts) else None


def summarize(results: list[dict]) -> dict:
    measured = [r for r in results if all(token_total(r[s]) is not None for s in ("baseline", "optimized"))]
    complete = [r for r in measured if all(r[s].get("complete") and not r[s].get("error")
                                         for s in ("baseline", "optimized"))]
    before = sum(token_total(r["baseline"]) for r in complete)
    after = sum(token_total(r["optimized"]) for r in complete)
    return {"cases": len(results), "complete_pairs": len(complete), "excluded_pairs": len(results) - len(complete),
            "baseline_tokens": before, "optimized_tokens": after, "saved_tokens": before - after,
            "saved_percent": round(100 * (before - after) / before, 2) if before else None,
            "baseline_correct": sum(r["baseline"]["correct"] for r in results),
            "optimized_correct": sum(r["optimized"]["correct"] for r in results),
            "regressions": [r["id"] for r in results if r["baseline"]["correct"] and not r["optimized"]["correct"]],
            "improvements": [r["id"] for r in results if not r["baseline"]["correct"] and r["optimized"]["correct"]],
            "errors": sum(bool(r[s].get("error")) for r in results for s in ("baseline", "optimized"))}


def new_report(cases, provider) -> dict:
    dataset = json.dumps([asdict(c) for c in cases], sort_keys=True)
    return {"version": "0.1.0", "created": datetime.now(timezone.utc).isoformat(),
            "source": "live provider usage", "provider": provider.name, "model": provider.model,
            "settings": {"temperature": 0, "max_tokens": provider.max_tokens, "stream": False},
            "dataset_sha256": hashlib.sha256(dataset.encode()).hexdigest(), "results": []}


def demo_report():
    return json.loads(files("token_goblin").joinpath("data/demo.json").read_text())
