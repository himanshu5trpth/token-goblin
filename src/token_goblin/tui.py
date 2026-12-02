"""A responsive terminal dashboard backed by the same evaluation reports."""

import asyncio
import difflib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.widgets import Frame, TextArea

from .engine import demo_report, load_cases
from .providers import Provider, read_key

HELP = """/demo              Open the illustrative offline demo
/compare           Preview the configured live run
/compare run       Start the previewed live run (two calls per case)
/tokens            Inspect separate input and output counts
/quality           Inspect reference checks and quality losses
/diff              Inspect the changed prompt
/history           Show saved local summary history
/budget            Show the persistent 50-call allowance
/help              Show commands
/quit              Exit

Choose provider, model, and dataset with launch flags. For example
apicc --provider hf --model MODEL --cases examples/cases.json --limit 2

Live runs write prompts and responses to the configured --output file.
History retains counts and scores. Ctrl+C or Ctrl+D exits when idle.
"""


def format_report(report: dict) -> str:
    s = report["summary"]
    before, after = s["baseline_tokens"], s["optimized_tokens"]
    width = 28
    scale = max(before, after, 1)
    bar_before = "█" * round(width * before / scale)
    bar_after = "█" * round(width * after / scale)
    percent = f"{s['saved_percent']:.2f}%" if s["saved_percent"] is not None else "unknown"
    lines = [f"{report['source']}  ·  {report['model']}", "",
             f"Original   {bar_before}  {before:,}", f"Optimized  {bar_after}  {after:,}", "",
             f"{s['saved_tokens']:,} tokens saved · {percent}",
             f"Correct answers   {s['baseline_correct']}/{s['cases']} → {s['optimized_correct']}/{s['cases']}",
             f"Quality losses    {len(s['regressions'])}   |   Improvements {len(s['improvements'])}",
             f"Complete pairs    {s['complete_pairs']}   |   Excluded pairs {s['excluded_pairs']}"]
    if not s["complete_pairs"]:
        lines[2:6] = ["Original   unknown", "Optimized  unknown", "", "Savings unknown — no complete measured pair"]
    if s.get("errors"):
        lines += [f"Request errors    {s['errors']} — inspect the report before retrying"]
    if s["regressions"]:
        lines += ["", "Review failed cases  " + ", ".join(s["regressions"])]
    return "\n".join(lines)


class Dashboard:
    def __init__(self, args, store, *, input=None, output=None):
        self.args, self.store = args, store
        self.report = demo_report()
        self.busy = False
        self.preview = None
        self.body = TextArea(text=format_report(self.report), read_only=True, scrollbar=True, wrap_lines=True)
        self.input = TextArea(height=1, prompt="goblin › ", multiline=False, accept_handler=self.submit)
        self.input.buffer.completer = WordCompleter(
            ["/help", "/demo", "/compare", "/tokens", "/quality", "/diff", "/history", "/budget", "/quit"])
        self.bindings = KeyBindings()
        self.bindings.add("c-c")(self.exit)
        self.bindings.add("c-d")(self.exit)
        self.application = Application(
            layout=Layout(HSplit([
                Window(FormattedTextControl([("class:brand", "  TOKEN GOBLIN"),
                                             ("", "    Give your tokens a smaller suitcase.")]), height=2),
                Window(FormattedTextControl(self.status), height=1),
                Frame(self.body, title="Tokens saved · answers checked"),
                Window(FormattedTextControl("  /compare  /tokens  /quality  /diff  /help"), height=1),
                self.input,
            ]), focused_element=self.input),
            key_bindings=self.bindings, full_screen=True, input=input, output=output, mouse_support=True,
            style=Style.from_dict({"brand": "bold #a3e635", "frame.border": "#65758b",
                                   "text-area": "", "status": "#a3e635"}),
        )

    def status(self):
        state = "Running — please wait" if self.busy else "Ready"
        return [("class:status", f"  {state}  ·  {self.store.used}/50 calls  ·  {self.args.provider}")]

    def exit(self, event=None):
        if self.busy:
            self.body.text += "\nThe current pair is still running. Reservations remain counted."
            return
        self.application.exit()

    def submit(self, buffer):
        command = buffer.text.strip()
        buffer.text = ""
        try:
            if command == "/compare run":
                if self.busy:
                    self.body.text = "A comparison is already running."
                elif self.preview is None:
                    self.body.text = "Run /compare to preview the dataset and export location first."
                else:
                    self.busy = True
                    self.application.create_background_task(self.run_live())
            else:
                self.body.text = self.handle(command)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self.body.text = str(error)
        return True

    def handle(self, command: str) -> str:
        if command in {"/quit", "/exit"}:
            self.exit()
            return "Closing"
        if command == "/demo":
            self.report = demo_report()
            return format_report(self.report)
        if command == "/budget":
            return f"{self.store.used}/50 attempts reserved. {50-self.store.used} remaining. Failed calls count."
        if command == "/history":
            return json.dumps(self.store.history(), indent=2)
        if command == "/compare":
            if not 1 <= self.args.limit <= 20:
                raise ValueError("Use --limit 1 to 20")
            self.preview = load_cases(self.args.cases)[:self.args.limit]
            return (f"{len(self.preview)} cases · up to {2*len(self.preview)} live calls\n"
                    f"Provider {self.args.provider}\nModel {self.args.model}\n"
                    f"Raw prompts and answers saved to {self.args.output}\n"
                    "Type /compare run to start.")
        if command == "/tokens":
            return "\n\n".join(
                r["id"] + "\n" + "\n".join(
                    f"{side}  input {r[side].get('input_tokens')} · output {r[side].get('output_tokens')}"
                    for side in ("baseline", "optimized")) for r in self.report["results"])
        if command == "/quality":
            return "\n\n".join(
                f"{r['id']} · {r['scorer']}\nExpected {r.get('expected') or r.get('required')}\n"
                + "\n".join(f"{side}  {'PASS' if r[side]['correct'] else 'FAIL'}\n{r[side]['text']}"
                            for side in ("baseline", "optimized")) for r in self.report["results"])
        if command == "/diff":
            return "\n\n".join(r["id"] + "\n" + "\n".join(difflib.unified_diff(
                r["prompts"]["baseline"].splitlines(), r["prompts"]["optimized"].splitlines(),
                fromfile="original", tofile="optimized", lineterm="")) for r in self.report["results"])
        return HELP if command in {"", "/help"} else "Unknown command.\n\n" + HELP

    async def run_live(self):
        from .cli import run_benchmark
        try:
            provider = Provider(self.args.provider, self.args.model, self.store,
                                read_key(self.args.provider, self.args.key_file), max_tokens=self.args.max_tokens)
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    self.report = await asyncio.get_running_loop().run_in_executor(
                        pool, lambda: run_benchmark(provider, self.preview, Path(self.args.output), self.args.resume))
                self.body.text = format_report(self.report)
            finally:
                provider.close()
        except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
            self.body.text = str(error)
        finally:
            self.busy = False
            self.preview = None
            self.application.invalidate()


def launch(args, store):
    Dashboard(args, store).application.run()
