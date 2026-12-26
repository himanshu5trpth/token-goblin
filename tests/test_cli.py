import pytest

from token_goblin import __version__, cli


def test_version_exits_without_live_setup(monkeypatch, capsys):
    def unexpected(*args, **kwargs):
        pytest.fail("Version should not open the ledger, read credentials or initialize a provider")

    for name in ("Store", "read_key", "Provider"):
        monkeypatch.setattr(cli, name, unexpected)

    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])

    assert exit_info.value.code == 0
    output = capsys.readouterr()
    assert output.out == f"{__version__}\n"
    assert output.err == ""
