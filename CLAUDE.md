# edgekit: working rules for Claude

Read both files before any task:

@INTENT.md @SPEC.md

## Rules

- Before changing code, read [`INTENT.md`](INTENT.md) and the relevant command section in [`SPEC.md`](SPEC.md)
- Never install anything on the Jetson's base system; all environments are containers
- Never edit or delete a test to make it pass; if a test is wrong, explain why and ask
- One branch / git worktree per task; commit after each working step with a message saying what was verified
- Every new check, command option or report field needs a test, including a case that must fail
- Report formats are contracts: change a schema only with an explicit instruction
- Never change an agent prompt, model or tool without running the offline evals and reporting the result
- No secrets in the repo (API keys go in environment variables)
- Write progress notes to `docs/progress.md` at the end of each session
- Each fact lives in exactly one file: the goal in [`INTENT.md`](INTENT.md), the design in [`SPEC.md`](SPEC.md), working rules here. Refer to the other file instead of repeating it
- When the design changes, update [`SPEC.md`](SPEC.md) in the same commit as the code
- Never change [`INTENT.md`](INTENT.md) without an explicit instruction

## How to verify

- `uv run pytest tests/unit` (also runs in CI)
- On the Jetson: `uv run pytest -m jetson tests/hardware`
- `uv run ruff check . && uv run mypy edgekit`
- Agent evals: `uv run python -m evals.offline` (any machine); `uv run python -m evals.hardware` (on the Jetson)