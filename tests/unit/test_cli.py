import pytest
import typer.main
from typer.testing import CliRunner

from edgekit.cli import app

COMMANDS = ["doctor", "env", "init", "export", "bench", "eval", "deploy", "clean"]
# doctor (task 01) and init (task 02) are implemented; see test_doctor_cmd.py and
# test_init_cmd.py.
STUBS = [name for name in COMMANDS if name not in ("doctor", "init")]

runner = CliRunner()


def test_help_lists_all_eight_commands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for name in COMMANDS:
        assert name in result.output


def test_registered_commands_are_exactly_the_eight() -> None:
    group = typer.main.get_command(app)
    assert sorted(group.commands) == sorted(COMMANDS)  # type: ignore[attr-defined]


@pytest.mark.parametrize("name", STUBS)
def test_stub_exits_2_and_says_not_implemented(name: str) -> None:
    result = runner.invoke(app, [name])
    assert result.exit_code == 2
    assert "not implemented yet" in result.output


def test_unknown_command_fails() -> None:
    result = runner.invoke(app, ["frobnicate"])
    assert result.exit_code != 0
