import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from token_goblin.cli import report_lock, run_benchmark
from token_goblin.engine import Case, compare, score, summarize
from token_goblin.optimize import select_context
from token_goblin.providers import Provider, normalize
from token_goblin.store import BudgetExceeded, Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "ledger.sqlite3")


def test_atomic_ceiling_survives_restart(store):
    def reserve(_):
        try:
            return store.reserve_pair("hf", "test")
        except BudgetExceeded:
            return []
    with ThreadPoolExecutor(max_workers=8) as workers:
        reservations = list(workers.map(reserve, range(30)))
    assert sum(map(len, reservations)) == 50
    assert Store(store.path).used == 50
    with pytest.raises(BudgetExceeded):
        store.reserve_pair("hf", "test")


def test_one_remaining_call_cannot_start_pair(store):
    with store.connect() as db:
        db.executemany("INSERT INTO attempts(provider, model) VALUES ('hf','test')", [()] * 49)
    with pytest.raises(BudgetExceeded):
        store.reserve_pair("hf", "test")
    assert store.used == 49


@pytest.mark.parametrize("name", ["hf", "openai", "anthropic"])
def test_provider_payload_and_usage(name, store):
    def handler(request):
        payload = json.loads(request.content)
        assert payload["temperature"] == 0
        assert payload["stream"] is False
        if name == "anthropic":
            assert request.headers["x-api-key"] == "test-key"
            assert payload["max_tokens"] == 256
            data = {"content": [{"type": "text", "text": "billing"}], "stop_reason": "end_turn",
                    "usage": {"input_tokens": 5, "output_tokens": 1, "cache_read_input_tokens": 2}}
        else:
            assert payload["max_completion_tokens" if name == "openai" else "max_tokens"] == 256
            data = {"choices": [{"message": {"content": "billing"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 7, "completion_tokens": 1}}
        return httpx.Response(200, json=data)
    provider = Provider(name, "test", store, "test-key", client=httpx.Client(transport=httpx.MockTransport(handler)))
    report = compare(Case("one", "compact", "Charged twice", labels=["billing", "support"], expected="billing"), provider)
    assert store.used == 2
    assert report["baseline"]["input_tokens"] == 7
    assert report["optimized"]["correct"]
    with pytest.raises(RuntimeError):
        provider.call("again", 1)


def test_timeout_is_counted_and_never_retried(store):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("secret request body")
    provider = Provider("hf", "test", store, "secret", client=httpx.Client(transport=httpx.MockTransport(handler)))
    case = Case("one", "compact", "Charged twice", labels=["billing"], expected="billing")
    result = compare(case, provider)
    assert len(calls) == store.used == 2
    assert result["baseline"]["error"] == "ReadTimeout"
    assert summarize([result])["excluded_pairs"] == 1


def test_distant_exception_is_retained():
    context = "Refund policy\nRefunds within 30 days.\n\nShipping\nFive days.\n\n" + "\n\n".join(
        f"Office {i}\nOpens at nine." for i in range(10)) + "\n\nException\nFinal sale is ineligible."
    selected, indices = select_context(context, "What is the refund deadline?", keep=1)
    assert "Final sale" in selected
    assert len(indices) < len(context.split("\n\n"))


def test_absent_overlap_preserves_document():
    assert select_context("Alpha\nA.\n\nBeta\nB.", "xyz")[0] == "Alpha\nA.\n\nBeta\nB."


def test_quality_missing_fact_and_truncation():
    case = Case("facts", "context", "Refund?", context="Policy", required=[["30 days"], ["final sale"]])
    assert not score(case, {"text": "30 days", "complete": True})
    assert score(case, {"text": "30 days except final sale", "complete": True})
    assert not score(case, {"text": "30 days except final sale", "complete": False})


def test_missing_usage_is_unknown():
    result = normalize("openai", {"choices": [{"message": {"content": "yes"}, "finish_reason": "stop"}]})
    assert result["input_tokens"] is None
    result["correct"] = True
    assert summarize([{"id": "x", "baseline": result, "optimized": result}])["saved_percent"] is None


def test_negative_savings_and_regression():
    before = {"input_tokens": 10, "output_tokens": 2, "complete": True, "correct": True}
    after = {"input_tokens": 20, "output_tokens": 2, "complete": True, "correct": False}
    summary = summarize([{"id": "x", "baseline": before, "optimized": after}])
    assert summary["saved_tokens"] == -10
    assert summary["regressions"] == ["x"]


def test_resume_does_not_repeat_and_rejects_changed_settings(store, tmp_path):
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "billing"}, "finish_reason": "stop"}],
                                        "usage": {"prompt_tokens": 5, "completion_tokens": 1}})
    provider = Provider("hf", "test", store, "test", client=httpx.Client(transport=httpx.MockTransport(handler)))
    cases = [Case("x", "compact", "Bill?", labels=["billing"], expected="billing")]
    output = tmp_path / "report.json"
    run_benchmark(provider, cases, output)
    run_benchmark(provider, cases, output, resume=True)
    assert store.used == 2
    provider.max_tokens = 100
    with pytest.raises(ValueError, match="settings"):
        run_benchmark(provider, cases, output, resume=True)


def test_concurrent_report_writers_are_rejected(tmp_path):
    path = tmp_path / "report.json"
    with report_lock(path):
        with pytest.raises(RuntimeError, match="Another process"):
            with report_lock(path):
                pytest.fail("A second writer acquired the lock")


@pytest.mark.parametrize("reason", ["length", "content_filter", "tool_calls"])
def test_incomplete_responses_fail_scoring(reason):
    response = normalize("openai", {"choices": [{"message": {"content": "billing"}, "finish_reason": reason}],
                                    "usage": {"prompt_tokens": 10, "completion_tokens": 1}})
    case = Case("x", "compact", "Invoice?", labels=["billing"], expected="billing")
    assert not score(case, response)
