# edgekit

An open-source Python toolkit (working name) that takes an NVIDIA Jetson from a fresh JetPack install to a running object-detection model. It diagnoses and sets up the software environment, builds TensorRT engines, measures them, and then returns the most accurate engine that meets your latency target within the allowed accuracy drop, or refuses and says why.

**Status: early, and not yet usable end to end.** Only the first few pieces exist, and none of the code has run on a Jetson. Read "What works today" before you try it.

The goal and scope are in [`INTENT.md`](INTENT.md), the design in [`SPEC.md`](SPEC.md), and the working rules for contributors and agents in [`CLAUDE.md`](CLAUDE.md).

## What it will do

v0.1 targets the Jetson Orin family on JetPack 6.x, with detection models from LibreYOLO (YOLOv9 first), batch size 1. It is a deterministic command-line tool, one command per step:

| Command  | Job |
| -------- | --- |
| `doctor` | Detect the device and versions, and test that each component actually works |
| `env`    | Build a container image in which `doctor` passes |
| `init`   | Create the folder and `deploy.yaml` for one model deployment |
| `export` | Turn a PyTorch checkpoint into TensorRT engines (FP16, INT8) |
| `bench`  | Measure latency of each engine |
| `eval`   | Measure accuracy (mAP) of each engine against the original model |
| `deploy` | Run the chain and choose the engine, or refuse and explain |
| `clean`  | Report, and with `--apply` delete, engines beaten on both speed and accuracy |

Each command writes a JSON report and exits 0 (success), 1 (a check or constraint failed) or 2 (could not run).

## What works today

Runs on any machine (Python 3.10 and [`uv`](https://docs.astral.sh/uv/)); no Jetson needed:

- **`init`**: creates the project folder, writes a validated `deploy.yaml`, and reports what it created and any warnings (unknown license, a model path that looks mistyped). It never downloads a model or uses the network.
- **`doctor --target host`**: the logic and the report format, tested against faked environments.
- **`deploy.yaml` and the report formats**: `DeployConfig` and the `bench.json` and `eval.json` models, exported as JSON Schemas in `edgekit/schemas/`.
- **The decision rules** for `deploy` and `clean`, as pure functions in `edgekit/decisions/` (see the next section). The `deploy` and `clean` *commands* are not built: `edgekit deploy` and `edgekit clean` are stubs that exit 2.

The commands `env`, `export`, `bench`, `eval`, `deploy` and `clean` are stubs. `doctor --target container:<image>` is not available yet.

```
uv sync
uv run edgekit init demo --model LibreYOLO9s.pt --model-source name --license MIT
uv run edgekit --help
```

## Not tested on hardware

Nothing has run on a Jetson yet. In particular:

- `doctor`: the real probes (torch, OpenCV, TensorRT, Docker with the NVIDIA runtime) have never run. The TensorRT smoke test is untested code. The L4T to JetPack table covers 36.3.0, 36.4.0 and 36.4.3 only. The format of `/etc/nv_tegra_release`, the message Docker prints for a missing image, and the GPU device node check are unconfirmed. The hardware tests exist in `tests/hardware/` and are skipped off-device.
- `bench` throttling detection and locking clocks (`--lock-clocks`) are designed in `SPEC.md` but not built, and how throttling is detected is not specified.
- The report formats are written from the design, not from real `bench` or `eval` output, so they may need to change once real output exists.
- Orin Nano is the intended test device; other Orin modules are only "expected to work".

Open design points are listed in [`docs/progress.md`](docs/progress.md).

## How the decision logic is verified

`deploy` and `clean` make the two decisions that matter, so their rules are pure functions (data in, verdicts out; no files, Docker or network) and are tested hard:

- **The rules** (full text in [`SPEC.md`](SPEC.md)):
  - `deploy` keeps the engines whose accuracy drop is within `max_acc_drop` and whose production p99 latency is at most `latency_target_ms × (1 − latency_margin)`. Among them it takes the most accurate one; engines within `acc_margin` of the best count as equally accurate, and the lowest p99 wins (then the engine path). If none passes, it refuses and gives every reason.
  - `clean` deletes an engine only if another engine in the same comparison group is at least as fast and as accurate and clearly better on one. It never deletes the chosen engine, an engine missing a report or its production-clocks run, or one whose measurement was thermally throttled.
  - Every limit and margin comparison has an absolute tolerance of 1e-9, so a decimal value exactly at a limit counts as at it.
- **Example tests** (`tests/unit/test_deploy_decision.py`, `test_clean_decision.py`): one test per case in the spec, including a 19.8 ms engine failing a 20 ms target with a 5% margin, a more accurate but slower engine winning, throttled and missing measurements, and a target that passes with locked clocks but fails at default clocks.
- **Property tests** (`tests/unit/test_decision_properties.py`, [`hypothesis`](https://hypothesis.readthedocs.io/)): for any generated input, `clean` never deletes the chosen, unmeasured or throttled engines, keeps at least one engine per group, and names a kept engine that really dominates every deleted one; both decisions are the same whatever the input order; and `deploy` never leaves a passing engine that is clearly more accurate than the one it chose. The checks use an independently written oracle, and generators draw values that land exactly on limits and margins.
- **The checks are themselves checked:** a committed test replaces the dominance rule with a wrong one and requires the property checks to fail. The tolerance and several deliberate mutations of the code were each shown to turn tests red.
- CI (GitHub Actions) runs ruff, mypy in strict mode and the unit tests on every push.

```
uv run pytest tests/unit
uv run ruff check . && uv run mypy edgekit
uv run python -m edgekit.schemas && git diff --exit-code edgekit/schemas/   # schemas are up to date
```

On a Jetson: `uv run pytest -m jetson tests/hardware`.

## License

Apache-2.0, see [`LICENSE`](LICENSE). Model weights keep their own licenses; edgekit records the license of the weights you use and `export` (not built yet) will refuse weights with none.
