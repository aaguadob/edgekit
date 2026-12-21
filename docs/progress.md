# Progress

## 2026-12-21: task 00, scaffold (branch `task/00-scaffold`)

Done:
- Renamed `intent.md`/`spec.md` to `INTENT.md`/`SPEC.md` and fixed the mangled links, so the `@INTENT.md @SPEC.md` imports in `CLAUDE.md` resolve (link text only, no wording changed).
- uv project (Python 3.10, Typer, pydantic; dev: pytest, ruff, mypy strict). `uv_build` with `module-root = ""` because the package sits at the repo root.
- `edgekit` CLI with eight stub commands; each prints "not implemented yet" and exits 2 (`edgekit/exit_codes.py` holds the shared 0/1/2 contract).
- Layout folders from SPEC with one-line READMEs; `.gitignore`; GitHub Actions CI.

Verified locally: `uv run ruff check .`, `uv run mypy edgekit`, `uv run pytest tests/unit` (11 passed, including a must-fail unknown-command case and an exact-command-set check); `uv run edgekit --help` lists all eight commands.

CI: the workflow ran on GitHub (public repo `aaguadob/edgekit`, Apache-2.0) and passed on commit 39f362c: sync, ruff, mypy, pytest all green. GitHub warns that checkout@v4 and setup-uv@v5 target Node 20 (deprecated); bump them in a later task. Hardware tests untouched.

History was rewritten before the first push so every commit uses the project identity (no work email).

Next: pick the next task (likely `doctor`: device detection and the five checks, with the report schema).

## 2026-12-21: task 01, doctor first version (branch `task/01-doctor`)

Done:
- `edgekit doctor` with `--target host` and `--report`; JSON report and on-screen summary; exit 0 (all pass) / 1 (a check failed) / 2 (could not run).
- Device detection (`edgekit/device.py`) from `/proc/device-tree/model` and `/etc/nv_tegra_release`; not a Jetson or unsupported device exits 2, lists the supported devices, and still writes a report (`supported: false`, `checks: []`, `result: fail`).
- All five checks (`edgekit/checks/`), each through probes (`edgekit/probes.py`); heavy packages are imported only inside probes, and a test asserts importing the CLI imports none of them.
- Every check runs; one that fails or raises never stops the others.
- Fixtures (`tests/unit/fixtures.py`) for a healthy JP 6.2 Orin Nano and each failing case.
- Hardware tests written and skipped off-Jetson (`tests/hardware/`).

Decisions (see the task 01 plan):
- `--target host` runs `docker_runtime` only; the other four checks run for container targets (task: env). SPEC.md updated in the same commit.
- `doctor` never pulls the test image (read-only). The container carries the `edgekit=1` label.
- No report schema change: unreadable versions are the string `"unknown"`.
- One test edit, approved in the plan: `test_cli.py` no longer expects `doctor` to be a stub.
- The L4T to JetPack pairs 36.3.0 to 6.0, 36.4.0 to 6.1 and 36.4.3 to 6.2 were checked against NVIDIA release notes. 36.4.4 (JetPack 6.2.1) is left out, so it reports `unknown`.

Verified locally: `uv run pytest tests/unit` (55 passed), `ruff check`, `ruff format --check`, `mypy` strict; `pytest -m jetson tests/hardware` gives 3 skipped; `uv run edgekit doctor` on the Mac exits 2 with "not a Jetson". CI on GitHub: passed for the branch (run 50773400173, commit a7d51af) before merging.

Not verified, needs the Jetson (task file, "Later"):
- Save real outputs as fixtures: `/proc/device-tree/model`, `/etc/nv_tegra_release` (does REVISION read "4.3"?), `/usr/local/cuda/version.json`, `dpkg-query` for TensorRT, `docker info`, and Docker's "Unable to find image" message.
- Missing test image: doctor decides by `docker image inspect` (exit code), with a stderr match as fallback. The real message of `docker run --pull never` for a missing image is unconfirmed (the daemon was not running on the Mac to read it).
- Labels: SPEC also requires `edgekit.key=<registry key>` on everything the tool creates; doctor's `--rm` test container has `edgekit=1` only, since doctor has no registry key. Open point for the env task.
- The TensorRT smoke test allocates buffers through torch CUDA, so in a container with CPU-only torch `trt_engine` fails too, with a detail that blames TensorRT.
- Confirm `L4T_BASE_IMAGE` (`nvcr.io/nvidia/l4t-base:r36.2.0`) and the GPU device node test (`/dev/nvhost-gpu` or `/dev/nvgpu/igpu0/ctrl`).
- The real torch, cv2 and TensorRT probes have never run; the TensorRT smoke test in particular is untested code.
- Then run the hardware tests and the container tests once `--target container` exists.

Next: task 02 (likely `env`, which brings `--target container:<image>`).

## Attribution note

Commit `e484e7c` ("doctor: report models and device detection") was written by both Claude Opus 5.5 and Claude Sonnet 5.5, because the session model changed while it was being written, but it carries only the `Co-Authored-By: Claude Sonnet 5.5` trailer. The commit is already published on `main`, so its history was deliberately not rewritten.

## Follow-up: unmapped L4T warning and `warnings` field (branch `fix/unmapped-l4t-warning`)

- Approved schema change: the doctor report has a top-level `warnings` list of `{"id", "message"}` (after `checks`, before `result`), always present, empty when none. SPEC.md updated in the same commit.
- An Orin on an L4T 36.x version missing from the JetPack table stays supported with `jetpack: "unknown"`, exit 0, and the warning `jetpack_unmapped` in the report and on screen.
- One test edit, approved with the schema change: the report key-list test expects `warnings`.
- CI on GitHub passed on the branch (head 8c9fc86) before merging with `--no-ff`.

## 2026-12-21: task 02, init (branch `task/02-init`)

Done:
- `edgekit init <name> --model <path|name> [--license <id>] [--force]` creates `deploy.yaml`, `models/`, `data/val/`, `data/calib/`, `engines/`, `reports/`, each leaf folder with a one-line README, plus `reports/init.json`.
- `DeployConfig` (`edgekit/deploy_config.py`) is the single definition of `deploy.yaml`; `load_deploy_config` is what the later commands should use. Errors name the field and the rule. JSON Schema exported to `edgekit/schemas/deploy.json` with `python -m edgekit.schemas`; a test fails if the committed file drifts from the model. `DeployConfig` is the authority, the schema its looser view.
- New dependency `pyyaml` (runtime; dev: `types-pyyaml`, `jsonschema`, `types-jsonschema`).

Decisions (see the task 02 plan):
- `--force` rewrites only what `init` writes and never deletes other files.
- The report is `<name>/reports/init.json`, written only when the project is created.
- All `deploy.yaml` fields are required except `clean`; unknown keys are rejected.
- `--model` is a local file when it exists or contains a `/`; otherwise it is a LibreYOLO model name. LibreYOLO names can end in `.pt` and are downloaded by name, so a suffix rule would misclassify them.
- Approved schema change (after the first review): `deploy.yaml` and `DeployConfig` gain a required `model_source` (`file` or `name`), so `export` reads it instead of re-deriving it from `model`. New `--model-source file|name` flag overrides the rule; warning `model_treated_as_name` for a missing `.pt` file recorded as a name. The existing test fixtures gained the new required field; no assertion was changed.
- Every user value is written to YAML through JSON quoting, so `NO`, `null`, `123` and `a: b # c` stay strings.
- One approved test edit: `test_cli.py` no longer expects `init` to be a stub.

Verified locally: `uv run pytest tests/unit` (147 passed), `ruff check`, `ruff format --check`, `mypy` strict, schema regenerates with no diff, and a real `edgekit init` run in a scratch folder (exit 0, existing folder exit 1, missing checkpoint exit 2).

Open points:
- A bare `foo.pt` that does not exist locally is recorded as a model name; `init` now warns (`model_treated_as_name`) and `--model-source file` makes it exit 2. A typo in a name that does not end in `.pt` is still only caught later, in the container.
- Any `--model` text containing a `/` is treated as a file path unless `--model-source name` is given (needed for Hugging Face-style ids such as `LibreYOLO/LibreYOLO9s`, if LibreYOLO accepts them; unconfirmed). The real spelling is `LibreYOLO9t.pt`-style (confirmed by the user from LibreYOLO usage: `LibreYOLO("LibreYOLO9t.pt")`); tests and examples now use it. Names ending in `.pt` therefore trigger `model_treated_as_name` in normal use.
- `created` in the report lists everything `init` wrote, including files it rewrote under `--force`.
- Not verified: that LibreYOLO resolves the recorded names, including `.pt` ones (needs the container). CI: branch head `c2561ed` run 50788638146 green; merge commit `61633bc` on `main` run 50788717387 green. Task brief moved to `docs/tasks/done/`.

Next: task 03 (likely `env`, which brings `--target container:<image>` for doctor).
