Objective changed during the task: deploy now picks the most accurate engine that meets the latency target. SPEC.md is the authority.

# Task 03: decision logic for deploy and clean (no Jetson needed)

Build the two decision rules from [SPEC.md](../../SPEC.md) as pure functions, plus the report formats they read. No measuring, no exporting, no deleting files yet.

## In scope now

- **Report models:** pydantic models for `reports/bench.json` and `reports/eval.json`, with exactly the fields [SPEC.md](../../SPEC.md) lists for `bench` and `eval`. Export both as JSON Schemas to `edgekit/schemas/`, like `deploy.json`. These become the contracts the real `bench` and `eval` commands must write later.
- **Deploy decision:** a pure function that takes the `DeployConfig`, the bench report and the eval report and returns a decision: the chosen engine, or a refusal, with a pass/fail reason for every engine (accuracy drop, p99 latency, or missing measurement).
- **Clean decision:** a pure function that takes the engine records (device, TensorRT version, validation-data hash, power mode, the `clean.fixed` fields, p99 latency, mAP, whether bench and eval reports exist, whether it is the chosen engine) and returns keep or delete for each, with the reason.
- Both functions do no file or network access: they receive data and return data.

## Rules to implement (from [SPEC.md](../../SPEC.md))

- Deploy: candidates are engines with accuracy drop ≤ `max_acc_drop`; of those, keep the ones with p99 model-only latency ≤ `latency_target_ms`; choose the fastest; none left → refuse
- Deploy tie-break (not yet in [SPEC.md](../../SPEC.md), add it): equal p99 → higher mAP50-95 → engine file name in alphabetical order, so the result is always the same
- Clean: compare only engines in the same group (device, TensorRT version, validation-data hash, power mode, every `clean.fixed` field); delete A only if some B is at least as fast and at least as accurate and clearly better on one, beyond `latency_margin` or `acc_margin`
- Clean never deletes: the chosen engine, or any engine missing a bench or an eval report

## Tests

- Example tests for every rule, including: all engines fail; exactly one passes; a tie; accuracy passes but latency fails; an INT8 engine beaten by FP16 on both → delete; a faster-but-less-accurate pair → keep both; a difference inside the margins → keep; different TensorRT versions → never compared; the chosen engine dominated → keep
- Property tests (add `hypothesis` as a dev dependency) that must hold for any generated input:
  1. Clean never deletes the chosen engine or an engine with a missing report
  2. Clean keeps at least one engine in every non-empty group
  3. Every deleted engine names a kept engine that dominates it
  4. Both decisions give the same result whatever the order of the input list
  5. If deploy chooses an engine, it meets both limits and no other engine that meets both is faster

## Not yet

- The `deploy` and `clean` commands themselves (they need `export`, `bench` and `eval`)
- Docker cleanup and actual file deletion
- Any change to the `doctor`, `init` or `deploy.yaml` formats

## Done when

1. All example and property tests pass
2. The bench and eval JSON Schemas are generated, and regenerating them leaves no diff
3. [SPEC.md](../../SPEC.md) has the deploy tie-break, in the same commit as the code
4. ruff, mypy (strict) and CI on GitHub pass

## How to work

- Branch `task/03-decision-logic`; plan mode first, wait for approval
- Follow [CLAUDE.md](../../CLAUDE.md); commit after each working step
- Write progress notes to `docs/progress.md`