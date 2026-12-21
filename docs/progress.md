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
