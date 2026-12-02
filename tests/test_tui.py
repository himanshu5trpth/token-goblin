import asyncio
from types import SimpleNamespace

import pytest

from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.input import DummyInput
from prompt_toolkit.key_binding.key_processor import KeyPress
from prompt_toolkit.keys import Keys
from prompt_toolkit.output import DummyOutput

from token_goblin.store import Store
from token_goblin.tui import Dashboard


def test_information_commands_spend_zero_calls(tmp_path):
    store = Store(tmp_path / "ledger.db")
    args = SimpleNamespace(provider="hf", model="test", limit=2, cases=None, output=tmp_path / "report.json")
    with create_pipe_input() as pipe:
        dashboard = Dashboard(args, store, input=pipe, output=DummyOutput())
        for command in ["/help", "/demo", "/tokens", "/quality", "/diff", "/history", "/budget", "/compare"]:
            assert dashboard.handle(command)
        assert "two" not in dashboard.handle("/budget")
    assert store.used == 0


@pytest.mark.asyncio
async def test_full_application_keyboard_navigation(tmp_path):
    store = Store(tmp_path / "ledger.db")
    args = SimpleNamespace(provider="hf", model="test", limit=2, cases=None, output=tmp_path / "report.json")
    class QuietInput(DummyInput):
        @property
        def closed(self):
            return False
    dashboard = Dashboard(args, store, input=QuietInput(), output=DummyOutput())
    async def commands():
        await asyncio.sleep(0.05)
        for command in ("/quality", "/quit"):
            dashboard.application.key_processor.feed_multiple(
                [KeyPress(char) for char in command] + [KeyPress(Keys.ControlM)])
            dashboard.application.key_processor.process_keys()
            await asyncio.sleep(0.05)
    dashboard.application.pre_run_callables.append(
        lambda: dashboard.application.create_background_task(commands()))
    await asyncio.wait_for(dashboard.application.run_async(), 3)
    assert store.used == 0
