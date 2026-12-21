# Progress

## 2026-12-21: task 00, scaffold (branch `task/00-scaffold`)

Done:
- Renamed `intent.md`/`spec.md` to `INTENT.md`/`SPEC.md` and fixed the mangled links, so the `@INTENT.md @SPEC.md` imports in `CLAUDE.md` resolve (link text only, no wording changed).
- uv project (Python 3.10, Typer, pydantic; dev: pytest, ruff, mypy strict). `uv_build` with `module-root = ""` because the package sits at the repo root.
- `edgekit` CLI with eight stub commands; each prints "not implemented yet" and exits 2 (`edgekit/exit_codes.py` holds the shared 0/1/2 contract).
- Layout folders from SPEC with one-line READMEs; `.gitignore`; GitHub Actions CI.

Verified locally: `uv run ruff check .`, `uv run mypy edgekit`, `uv run pytest tests/unit` (11 passed, including a must-fail unknown-command case and an exact-command-set check); `uv run edgekit --help` lists all eight commands.

Not verified: the CI workflow has never run (no git remote configured). Hardware tests untouched.

Next: pick the next task (likely `doctor`: device detection and the five checks, with the report schema).
