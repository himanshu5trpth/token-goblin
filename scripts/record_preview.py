"""Replay captured CLI output and actual offline TUI command results as a GIF."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont
from prompt_toolkit.input import DummyInput

from render_demo import FixedOutput, frame
from token_goblin.store import Store
from token_goblin.tui import Dashboard

ROOT = Path(__file__).resolve().parents[1]
FONT_PATH = "consola.ttf"
FONT = ImageFont.truetype(str(FONT_PATH), 18)
SMALL = ImageFont.truetype(str(FONT_PATH), 15)
BG = "#0b1018"
TEXT = "#d7e1eb"
GREEN = "#b5ee70"
AMBER = "#f5c478"


def shell(command, output=""):
    image = Image.new("RGB", (1044, 648), BG)
    draw = ImageDraw.Draw(image)
    draw.text((28, 30), "goblin $ " + command, font=FONT, fill=GREEN)
    for index, line in enumerate(output.splitlines()):
        color = AMBER if "Quality losses" in line or "Correct answers" in line else TEXT
        draw.text((28, 80 + index * 27), line, font=FONT, fill=color)
    return image


def chrome(content):
    image = Image.new("RGB", (1108, 758), "#172132")
    image.paste(content, (32, 64))
    draw = ImageDraw.Draw(image)
    for x, color in [(48, "#ed8a90"), (70, "#f5c478"), (92, "#a9d982")]:
        draw.ellipse((x, 28, x + 10, 38), fill=color)
    draw.text((133, 24), "TOKEN GOBLIN   /   OFFLINE DEMO", font=SMALL, fill=TEXT)
    draw.text((36, 724), "Illustrative token counts  |  Real command output  |  Zero API calls", font=SMALL,
              fill="#b4c2d6")
    return image


def main():
    python = ROOT / ".conda/apicc/python.exe"
    if not python.is_file():
        python = Path(sys.executable)
    captured = subprocess.run([str(python), "-m", "token_goblin", "demo"], cwd=ROOT,
                              capture_output=True, encoding="utf-8", check=True).stdout.strip()
    args = SimpleNamespace(provider="hf", model="demo", limit=2, cases=None,
                           output=Path(".goblin/report.json"))
    dashboard = Dashboard(args, Store(), input=DummyInput(), output=FixedOutput())
    trace = [{"command": "apicc demo", "output": captured}]
    frames, durations = [], []

    def add(content, milliseconds):
        frames.append(chrome(content))
        durations.append(milliseconds)

    add(shell(""), 500)
    for index in range(1, len("apicc demo") + 1):
        add(shell("apicc demo"[:index]), 80)
    lines = captured.splitlines()
    for index in range(3, len(lines) + 3, 3):
        add(shell("apicc demo", "\n".join(lines[:index])), 180)
    add(shell("apicc demo", captured), 2700)
    add(frame(dashboard), 1100)
    for command in ("/tokens", "/quality", "/diff"):
        for index in range(1, len(command) + 1):
            dashboard.input.text = command[:index]
            dashboard.application.render_counter += 1
            add(frame(dashboard), 95)
        dashboard.input.buffer.validate_and_handle()
        dashboard.body.buffer.cursor_position = 0
        dashboard.application.render_counter += 1
        trace.append({"command": command, "output": dashboard.body.text})
        add(frame(dashboard), 3100 if command != "/diff" else 2200)
    # Finish on the summary, retaining the visible quality loss.
    dashboard.input.text = "/demo"
    dashboard.input.buffer.validate_and_handle()
    dashboard.body.buffer.cursor_position = 0
    dashboard.application.render_counter += 1
    add(frame(dashboard), 2500)
    joined = json.dumps(trace, ensure_ascii=False)
    for private in (str(ROOT), str(Path.home()), "hf_", "sk-"):
        assert private not in joined, "Private data appeared in demo output"
    path = ROOT / "assets/terminal-preview.gif"
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=durations, loop=0,
                   optimize=True, disposal=2)
    frames[-1].save(ROOT / "assets/terminal-preview.png")
    (ROOT / ".goblin/demo-capture.json").write_text(json.dumps(trace, indent=2), encoding="utf-8")
    print(json.dumps({"frames": len(frames), "seconds": sum(durations) / 1000,
                      "bytes": path.stat().st_size, "capture": "CLI subprocess and TUI buffer submission",
                      "privacy_check": "passed", "inference_calls": 0}))


if __name__ == "__main__":
    main()
