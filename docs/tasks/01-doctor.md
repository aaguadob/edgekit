# Task 01: doctor, first version (no Jetson yet)

Build `doctor` as specified in [SPEC.md](../../SPEC.md), section "doctor". This task builds everything that can be tested without a Jetson; the hardware part follows when the device arrives.

## In scope now

- `edgekit doctor` with `--target host` and `--report <path>`
- The JSON report and the on-screen summary, exactly as in [SPEC.md](../../SPEC.md)
- Exit codes 0 / 1 / 2, and running every check without stopping at the first failure
- Device detection from `/proc/device-tree/model` and `/etc/nv_tegra_release`; unsupported device → exit 2 with the list of supported devices
- All five checks: `docker_runtime`, `torch_cuda`, `opencv_cuda`, `numpy_compat`, `trt_engine`, each with a `detail` and, when it fails, a `fix`

## Design requirement: probes

- Every check gets its information through a small probe function (read a file, import a package and query it, run a command), never by reading files or importing PyTorch, OpenCV or TensorRT directly
- Tests replace the probes with fakes, so all logic runs on a Mac without CUDA
- Probes for PyTorch, OpenCV and TensorRT import those packages only inside the probe, so the tool itself never needs them installed on the base system

## Test fixtures (fake environments)

- `jp62_orin_nano`: a healthy JetPack 6.2 Orin Nano, every check passes
- One fixture per failing case: NumPy 2, CPU-only PyTorch, OpenCV without CUDA, TensorRT engine build fails, Docker without the NVIDIA runtime
- `unsupported_device`: a non-Orin device
- Fixture file contents follow documented formats; mark each with a comment saying it is not yet confirmed on real hardware

## Not yet

- `--target container:<image>` (comes with `env`)
- Hardware tests (`@pytest.mark.jetson`): write them now, they are skipped on the Mac
- Any change to the report schema in [SPEC.md](../../SPEC.md)

## Done when

1. `uv run pytest tests/unit` passes, with a passing and a failing case for every check
2. A test shows that one failing check does not stop the others and the report lists all failures
3. `uv run edgekit doctor` on the Mac exits 2 with a clear "not a Jetson" message
4. ruff and mypy (strict) pass

## Later, when the Jetson arrives

1. Save the real outputs of the probed files and commands as fixtures; rerun the unit tests and fix any format mismatch
2. Run the hardware tests: a known-good container passes; a deliberately broken one (NumPy 2, OpenCV without CUDA) fails exactly those two checks

## How to work

- Branch `task/01-doctor`; plan mode first, wait for approval
- Follow [CLAUDE.md](../../CLAUDE.md); commit after each working step
- Write progress notes to `docs/progress.md`