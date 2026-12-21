# Task: scaffold the repo

Build: the structure in [SPEC.md](../../../SPEC.md), section "Repo layout", and the tooling in "Tech stack".

In scope now:

- pyproject.toml with uv: Python 3.10, Typer, pydantic; dev tools pytest, ruff, mypy

- the edgekit package with `cli.py` and one stub per command

  (each prints "not implemented yet" and exits with code 2)

- empty folders from the layout, each with a one-line README saying what goes there

- .gitignore: Python defaults plus engines/, reports/, .edgekit/

- GitHub Actions CI running ruff, mypy and pytest on tests/unit

- one unit test: `edgekit --help` lists all eight commands

Not yet: any real command logic, schemas, agents.

Done when: `uv run edgekit --help` shows the eight commands, and

  ruff, mypy and pytest pass locally.