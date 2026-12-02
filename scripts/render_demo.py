"""Render real TUI layout cells as a small, reproducible GIF and PNG."""

import tempfile
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont
from prompt_toolkit.application.current import set_app
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input import DummyInput
from prompt_toolkit.output import DummyOutput

from token_goblin.store import Store
from token_goblin.tui import Dashboard

ROOT = Path(__file__).resolve().parents[1]


class FixedOutput(DummyOutput):
    def __init__(self, columns=92, rows=28):
        self.columns, self.rows = columns, rows

    def get_size(self):
        return Size(rows=self.rows, columns=self.columns)


def frame(dashboard, columns=92, rows=28):
    output = FixedOutput(columns, rows)
    dashboard.application.renderer.output = output
    # The renderer runs synchronously here, with empty in-memory history.
    for control in (dashboard.body, dashboard.input):
        control.buffer._load_history_task = True
    with set_app(dashboard.application):
        dashboard.application.renderer.render(dashboard.application, dashboard.application.layout)
    screen = dashboard.application.renderer.last_rendered_screen
    image = Image.new("RGB", (columns * 11 + 32, rows * 22 + 32), "#101820")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("consola.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    for row in range(rows):
        for column in range(columns):
            char = screen.data_buffer[row][column]
            color = "#b5ee70" if "brand" in char.style or "status" in char.style else "#d7e1eb"
            draw.text((16 + column * 11, 16 + row * 22), char.char, font=font, fill=color)
    return image


def main():
    with tempfile.TemporaryDirectory() as temporary:
        args = SimpleNamespace(provider="hf", model="demo", limit=2, cases=None,
                               output=Path(".goblin/report.json"))
        dashboard = Dashboard(args, Store(Path(temporary) / "ledger.db"), input=DummyInput(), output=FixedOutput())
        frames = []
        for command in ("/demo", "/tokens", "/quality", "/diff", "/help"):
            dashboard.body.text = dashboard.handle(command)
            dashboard.input.text = command
            dashboard.body.buffer.cursor_position = 0
            frames.append(frame(dashboard))
        assets = ROOT / "assets"
        assets.mkdir(exist_ok=True)
        frames[0].save(assets / "terminal.png")
        frames[0].save(assets / "demo.gif", save_all=True, append_images=frames[1:], duration=2400, loop=0)
        frame(dashboard, columns=48, rows=22).save(assets / "terminal-narrow.png")
        print("Rendered app layout at 92 and 48 columns")


if __name__ == "__main__":
    main()
