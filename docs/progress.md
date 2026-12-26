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

## Task 03: decision logic for deploy and clean

Done on branch `task/03-decision-logic`: `edgekit/decisions/deploy.py` (`decide_deploy`) and `edgekit/decisions/clean.py` (`decide_clean`), both pure (data in, data out), plus the `bench.json` and `eval.json` report models (`BenchReport`, `EvalReport` in `edgekit/report.py`) and their schemas in `edgekit/schemas/`.

Decisions (agreed in the plan):
- bench and eval reports carry the doctor/init envelope (`timestamp`, `warnings`, `result`). A failed engine has `status: failed` and an `error` and no measurements; deploy treats it as a missing measurement and repeats the error.
- An `ok` bench engine has `power_mode` and `runs`: at most one run per clocks condition (`locked`, `default`), each with `model_only`, `end_to_end`, `throttled` and `temperature_c`.
- `deploy.yaml` gained `production_clocks: locked | default` (optional, default `locked`). Deploy and clean judge each engine by its production-clocks run only; no such run is a missing measurement. This replaces the earlier idea of a `clocks_locked` group-key field.
- A throttled production run fails in deploy ("measurement invalid: thermal throttling") and is kept and never compared in clean.
- `latency_margin` is a fraction of the slower engine's p99; `acc_margin` is in mAP50-95 points; a difference exactly at a margin is not "clearly better".
- The clean group key includes the class list, as SPEC says (the task brief listed only the validation hash).
- **Deploy objective changed (your instruction, after the first version):** deploy now returns the most accurate engine that meets the latency target, not the fastest. Passing = accuracy drop ≤ `max_acc_drop` and production p99 ≤ `latency_target_ms × (1 − latency_margin)`. Among passing engines, M is the best mAP50-95; those with `M − mAP ≤ acc_margin` count as equally accurate and the lowest p99 wins, then the engine path. INTENT.md's Purpose sentence was changed with your explicit approval, and SPEC.md in the same commit. The task brief (`docs/tasks/03-decision-logic.md`) still says "choose the fastest" and "tie-break: higher mAP"; it is your file and I left it, so SPEC.md is the authority.
- **Margins moved (your instruction, after the objective change):** `latency_margin` and `acc_margin` left the `clean:` section for a new optional top-level `noise:` section of `DeployConfig` (defaults 0.05 and 0.2), used by both deploy and clean. `clean:` keeps only `fixed`. A `deploy.yaml` that still has the margins inside `clean:` is rejected as an unknown key, on purpose. I had first read "keep the noise section move from before" the other way; you corrected me.
- Property 5 is replaced by: no passing engine has mAP clearly higher than the chosen one beyond `acc_margin`. I also kept two sanity checks in that test (the chosen engine passes both limits, and among the equally accurate engines it has the lowest p99, then path). Two of my own earlier example tests encoded the old objective ("the fastest passing engine wins", "a value exactly at a limit passes") and were rewritten for the new rule.
- Float boundaries: the first version compared with plain `<=`/`>`, and `40.0 − 39.8` is `0.20000000000000284`, so 39.8 fell outside a 0.2 margin of 40.0 and clean deleted an engine that was exactly at its margin (found in review; my boundary tests had used values that are exact in binary, and the property oracle shared the implementation's expression). Now every comparison against a limit or margin goes through `exceeds`/`within` in `edgekit/decisions/__init__.py` (tolerance 1e-9), in deploy (accuracy drop, p99 limit, equally accurate) and in clean (the two "clearly better" tests). The property oracles write the rules out literally in a different algebraic form, and the generators now include values that land exactly on limits and margins; with the tolerance set to 0 the properties fail.
- A deletion names a dominator that is itself kept (fastest, then most accurate, then path), so every deletion points at an engine that stays.
- `decide_clean(records, clean, noise, production_clocks)`. The `dominates_fn` parameter was removed (your instruction); the must-fail property test now monkeypatches `edgekit.decisions.clean.dominates` instead.

Verified locally: `ruff check`, `ruff format --check`, `mypy edgekit` strict, 248 unit tests with and without `CI=1` (hypothesis profile), schemas regenerate with no diff. The property tests were also run against seven deliberate mutations of the real code (not committed); each turned a property red. One early version of the generator rarely produced engines in the same group, so a mutation went unnoticed; it now draws from a few shared groups.

Open points:
- `clean` needs device, TensorRT version, validation-data hash and class list for every engine, but the bench and eval reports (as specified) carry none of them. The `clean` command must collect them from the export and eval context; neither is recorded yet.
- How `bench` decides that a run was thermally throttled is not specified; it is built with the `bench` command. SPEC only says the run is marked `throttled` and is then invalid.
- Locking clocks from the base system with an explicit `--lock-clocks` flag, always restoring them, is built with the `bench` command (SPEC records the rule).
- `DeployDecision` and `CleanVerdict` are internal dataclasses; the `deploy.json` and `clean.json` report schemas come with the commands.
- Attribution: commit `085ac5b` (the task brief with link fixes) carries a `Claude Opus 5.5` trailer because it was made in the turn that planned the task. Commit `35f2ec5` (report models, `production_clocks`, schemas) was written by both Opus 5.5 (its first test file, before the session switched model) and Sonnet 5.5 (the rest), but carries only the Sonnet trailer. It is already pushed, so it is not rewritten. The remaining commits were written by Sonnet 5.5.


Merged (`--no-ff`, `84c67ee`); CI on `main` passed (run 50844299604). The brief moved to `docs/tasks/done/`. No fresh-clone check was run on the final head (the lockfile did not change in the last two commits).

Correction to commit `ce36f15`: its message says "no assertion was edited", which is wrong. Three assertions in `tests/unit/test_deploy_config.py` changed with the margin move, as you instructed: `test_the_spec_template_loads` reads `cfg.noise.latency_margin` instead of `cfg.clean.latency_margin`; `test_clean_section_is_optional_and_defaults_to_the_spec_values` lost its two margin assertions and now checks only `fixed` (the margin defaults are asserted in the new `test_noise_section_is_optional_and_defaults_to_the_spec_values`); `test_negative_margins_are_rejected` now edits `noise` instead of `clean`. The commit is pushed, so it is corrected here instead of rewritten.

Open point: `_fixed_names_real_fields` excludes only `clean`, so `clean.fixed: [noise]` validates and would group engines by their noise margins, which is meaningless. Excluding `noise` too changes what `deploy.yaml` accepts, so it waits for your decision.

## 2026-12-26: report context, `clean.fixed` allowlist, README (branch `task/04-report-context`)

Done, on your instruction (contract changes):
- `clean.fixed` is an allowlist: only `model` and `imgsz`, each at most once; anything else is rejected with a message naming the allowed fields. This also closes the `clean.fixed: [noise]` open point. One test of mine changed because `precisions` is no longer allowed: `test_list_valued_fixed_fields_group_correctly` became `test_fixed_model_groups_by_model_and_imgsz_together`. `test_clean_fixed_must_name_real_fields` is unchanged and still passes.
- `bench.json` has a required `system` block (doctor's `SystemInfo`: device, L4T, JetPack, CUDA, TensorRT, Python). `eval.json` has required `val_data_hash` (non-empty string; the hash algorithm is not fixed yet) and `classes` (non-empty, unique, non-empty names). With these, the group key of `clean` can be filled from reports: device and TensorRT from bench, hash and classes from eval. Power mode was already per bench engine. Schemas, tests and SPEC.md updated in the same commit.
- `README.md`: what the tool does, what works today, what is untested on hardware, how the decision logic is verified.
- Merged branches deleted locally and on GitHub.

## Project paused (2026-12-26): waiting for the Jetson

Nothing more is planned until the device arrives. Next steps, in order:

1. Finish task 01 on the Jetson: run `uv run pytest -m jetson tests/hardware`; save real outputs as fixtures (`/proc/device-tree/model`, `/etc/nv_tegra_release`, `/usr/local/cuda/version.json`, `dpkg-query` for TensorRT, `docker info`, the message for a missing image); confirm `L4T_BASE_IMAGE` and the GPU device node check; check the TensorRT smoke test (it allocates through torch CUDA); decide the `edgekit.key` label question.
2. `env` and `doctor --target container:<image>`: registry first, then the agent loop and its evals (`evals/`).
3. `export` (ONNX, FP16, then INT8 with explicit quantization), then `bench` (CUDA-event timing, `system` block, throttling detection which is still unspecified, `--lock-clocks` with guaranteed restore), then `eval` (`val_data_hash`, `classes`, the reference model). Check the bench and eval report formats against real output; they were written from the design.
4. The `deploy` and `clean` commands around `decide_deploy` and `decide_clean`: read the reports and `deploy.yaml`, build the `EngineRecord`s (device, TensorRT, data hash, classes from the reports), write `deploy.json` and `clean.json` (their formats are not defined yet), copy the chosen engine, delete files and Docker items only with `--apply`.
5. Hardware tests and evals from SPEC (the INT8-with-wrong-calibration case, the end-to-end `deploy` run), the Claude Code skill, and the quickstart check on a fresh JetPack 6.2.

Not decided: the hash algorithm for `val_data_hash`; the formats of `deploy.json` and `clean.json`; whether `doctor` should carry the `edgekit.key` label.
