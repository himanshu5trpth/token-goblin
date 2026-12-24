"""Command line entry points and resumable paired benchmarks."""

import argparse
import csv
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from . import __version__
from .engine import compare, demo_report, load_cases, new_report, summarize
from .providers import Provider, read_key
from .store import Store


def write_report(path: Path, report: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


@contextmanager
def report_lock(output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.with_suffix(output.suffix + ".lock").open("a+b") as handle:
        handle.write(b"0")
        handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("Another process is writing this report.") from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def run_benchmark(provider, cases, output: Path, resume=False, progress=None):
    with report_lock(output):
        return _run_benchmark(provider, cases, output, resume, progress)


def _run_benchmark(provider, cases, output: Path, resume=False, progress=None):
    report = new_report(cases, provider)
    if output.exists():
        if not resume:
            raise ValueError("Output exists. Use --resume or select a fresh output path.")
        old = json.loads(output.read_text(encoding="utf-8"))
        for key in ("dataset_sha256", "provider", "model", "settings", "version"):
            if old.get(key) != report[key]:
                raise ValueError(f"Resume configuration changed at {key}.")
        report = old
    finished = {r["id"] for r in report["results"]}
    for index, case in enumerate(cases):
        if case.id in finished:
            continue
        report["results"].append(compare(case, provider, reverse=bool(index % 2)))
        report["summary"] = summarize(report["results"])
        report["calls_reserved"] = provider.store.used
        write_report(output, report)
        if progress:
            progress(report)
        if report["results"][-1]["baseline"].get("error") or report["results"][-1]["optimized"].get("error"):
            break
    report["summary"] = summarize(report["results"])
    provider.store.save({"source": report["source"], "model": report["model"], **report["summary"]})
    return report


def _csv_cell(value):
    if not isinstance(value, str):
        return value
    # Some spreadsheet importers ignore whitespace before a formula.
    prefixes = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(prefixes):
        return "'" + value
    return value


def export_csv(source: Path, output: Path):
    report = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(report["results"], list):
        raise TypeError("Expected a list of report results.")
    sides = ("baseline", "optimized")
    fields = ("input_tokens", "output_tokens", "correct")
    header = ["id", "provider", "model"] + [f"{side}_{field}" for side in sides for field in fields]
    rows = []
    for pair in report["results"]:
        row = [pair["id"], report["provider"], report["model"]]
        for side in sides:
            if not isinstance(pair[side], dict):
                raise TypeError(f"Invalid {side} result.")
            row.extend(pair[side].get(field) for field in fields)
        rows.append([_csv_cell(value) for value in row])

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Token Goblin — measure tokens saved and answers lost")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("command", nargs="?", choices=["tui", "demo", "benchmark", "budget", "export"], default="tui")
    parser.add_argument("--provider", choices=["hf", "openai", "anthropic"], default="hf")
    parser.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct:featherless-ai")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--report", type=Path, help="Saved benchmark JSON to export")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--key-file")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    args = parser.parse_args(argv)
    try:
        if args.command == "export":
            if not args.report or not args.output:
                raise ValueError("Use export --report INPUT.json --output OUTPUT.csv.")
            export_csv(args.report, args.output)
            return 0
        if args.report:
            raise ValueError("--report is only available with export.")
        args.output = args.output or Path(".goblin/report.json")
        store = Store()
        if args.command == "budget":
            print(f"{store.used}/50 live calls reserved. {50 - store.used} remaining.")
            return 0
        if args.command == "demo":
            report = demo_report()
        elif args.command == "tui":
            from .tui import launch
            launch(args, store)
            return 0
        else:
            if not 1 <= args.limit <= 20 or args.max_tokens < 1:
                raise ValueError("Use --limit 1 to 20 and a positive --max-tokens.")
            if args.provider != "hf" and args.model.startswith("Qwen/"):
                raise ValueError("Supply --model for the chosen provider.")
            cases = load_cases(args.cases)[:args.limit]
            provider = Provider(args.provider, args.model, store, read_key(args.provider, args.key_file),
                                max_tokens=args.max_tokens)
            try:
                report = run_benchmark(provider, cases, args.output, args.resume)
            finally:
                provider.close()
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            from .tui import format_report
            print(format_report(report))
        if args.command == "demo":
            return 0
        return 2 if report["summary"]["regressions"] or report["summary"]["excluded_pairs"] else 0
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
        print(f"Token Goblin — {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
