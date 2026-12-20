import csv
import json

from token_goblin import cli


def test_export_offline(tmp_path, monkeypatch):
    def unexpected(*args):
        raise AssertionError("Export should not touch the ledger, keys or providers")

    for name in ("Store", "read_key", "Provider"):
        monkeypatch.setattr(cli, name, unexpected)
    report = tmp_path / "run.json"
    output = tmp_path / "out" / "pairs.csv"
    pair = {"id": "café, 1", "baseline": {"input_tokens": 12, "output_tokens": 0, "correct": True},
            "optimized": {"input_tokens": None, "correct": False, "text": "private answer"}}
    data = {"model": "a,b", "provider": "hf", "results": [pair, dict(pair, id="2")]}
    report.write_text(json.dumps(data), encoding="utf-8")
    args = ["export", "--report", str(report), "--output", str(output)]
    assert cli.main(args) == 0
    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["id"] for row in rows] == ["café, 1", "2"]
    assert rows[0] == {"id": "café, 1", "model": "a,b", "provider": "hf",
                       "baseline_input_tokens": "12", "baseline_output_tokens": "0",
                       "optimized_input_tokens": "", "optimized_output_tokens": "",
                       "baseline_correct": "True", "optimized_correct": "False"}
    assert cli.main(args) == 1
    assert cli.main(args[:-1] + [str(report)]) == 1
    assert json.loads(report.read_text(encoding="utf-8")) == data


def test_export_escapes_formula_leading_text(tmp_path):
    report = tmp_path / "run.json"
    output = tmp_path / "pairs.csv"
    ids = ["=1+2", "+42", "-1", "@name", "  =1", "\tvalue", "\rvalue", "\nvalue", "＝1"]
    pairs = [{"id": case_id, "baseline": {"input_tokens": 0}, "optimized": {}} for case_id in ids]
    data = {"model": "=SUM(1,2)", "provider": "+provider", "results": pairs}
    report.write_text(json.dumps(data), encoding="utf-8")

    assert cli.main(["export", "--report", str(report), "--output", str(output)]) == 0
    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["id"] for row in rows] == ["'" + case_id for case_id in ids]
    assert rows[0]["model"] == "'=SUM(1,2)"
    assert rows[0]["provider"] == "'+provider"
    assert rows[0]["baseline_input_tokens"] == "0"
    assert rows[0]["optimized_input_tokens"] == ""
    assert json.loads(report.read_text(encoding="utf-8")) == data


def test_bad_pair_leaves_no_partial_export(tmp_path):
    report = tmp_path / "run.json"
    report.write_text('{"provider":"hf","model":"a","results":[{}]}', encoding="utf-8")
    output = tmp_path / "pairs.csv"
    assert cli.main(["export", "--report", str(report), "--output", str(output)]) == 1
    assert not output.exists()
