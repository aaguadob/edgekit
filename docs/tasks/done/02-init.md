# Task 02: init

Build `init` as specified in [SPEC.md](../../SPEC.md), section "init". This completes Phase 1. No Jetson is needed.

## In scope now

- `edgekit init <name> --model <path or LibreYOLO model name> [--force]`
- Creates the project folder from [SPEC.md](../../SPEC.md): `deploy.yaml`, `models/`, `data/val/`, `data/calib/`, `engines/`, `reports/`, each folder with a one-line README saying what goes there
- `--model` with a local file path: copy the checkpoint into `models/` and point `deploy.yaml` at it
- `--model` with a LibreYOLO model name: record the name in `deploy.yaml` only. Do not download it and do not import LibreYOLO: `init` runs on the base system, where LibreYOLO is not installed. The download happens later, inside the container
- `deploy.yaml` from the template in [SPEC.md](../../SPEC.md), including `model_license` and the `clean` section
- `model_license`: filled from `--license <id>` if given; otherwise set to `UNKNOWN` with a warning (`export` refuses `UNKNOWN` later)
- A `reports/init.json` report with the same shape conventions as `doctor`: what was created, the `warnings` list, the result

## The deploy.yaml contract

- One pydantic model, `DeployConfig`, is the single definition of `deploy.yaml`. `export`, `bench`, `eval`, `deploy` and `clean` will all load it through this model
- Export it as a JSON Schema to `schemas/deploy.json`
- Validation errors name the field and what is wrong (e.g. "latency_target_ms must be > 0")
- Do not add fields beyond [SPEC.md](../../SPEC.md) without asking

## Not yet

- Downloading models, validating that the checkpoint loads, or checking dataset contents (those need the container)
- Any change to the doctor report or other schemas

## Done when

1. Unit tests: a project is created with every folder and a `deploy.yaml` that validates against `schemas/deploy.json`
2. Unit tests: an existing folder → exit 1 without `--force`; with `--force` it is overwritten; a missing local checkpoint path → exit 2 with a clear message
3. Unit tests: a model name is recorded without any network call or LibreYOLO import; no `--license` → `UNKNOWN` plus a warning in the report
4. Unit tests: `DeployConfig` rejects an invalid `deploy.yaml` (missing field, negative latency, unknown precision) with a message naming the field
5. ruff, mypy (strict) and CI on GitHub pass

## How to work

- Branch `task/02-init`; plan mode first, wait for approval
- Follow [CLAUDE.md](../../CLAUDE.md); commit after each working step
- Write progress notes to `docs/progress.md`