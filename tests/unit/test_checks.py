import subprocess
import sys
from dataclasses import replace

import fixtures as fx

from edgekit.checks import (
    CONTAINER_CHECKS,
    HOST_CHECKS,
    docker_runtime,
    numpy_compat,
    opencv_cuda,
    torch_cuda,
    trt_engine,
)
from edgekit.probes import CmdResult, NumpyInfo, Probes, real_probes


def recording(base: Probes) -> tuple[Probes, list[list[str]]]:
    calls: list[list[str]] = []

    def run_cmd(cmd):  # type: ignore[no-untyped-def]
        calls.append(list(cmd))
        return base.run_cmd(cmd)

    return replace(base, run_cmd=run_cmd), calls


# --- docker_runtime ----------------------------------------------------------


def test_docker_runtime_passes_on_healthy_host() -> None:
    r = docker_runtime.check(fx.jp62_orin_nano())
    assert (r.id, r.status, r.fix) == ("docker_runtime", "pass", None)


def test_docker_runtime_fails_when_docker_is_missing() -> None:
    p = fx.with_commands(fx.healthy(), docker_info=CmdResult(127))
    r = docker_runtime.check(p)
    assert r.status == "fail" and r.fix and "install" in r.fix.lower()


def test_docker_runtime_fails_without_nvidia_runtime() -> None:
    r = docker_runtime.check(fx.docker_no_nvidia_runtime())
    assert r.status == "fail" and "nvidia" in r.detail.lower() and r.fix


def test_docker_runtime_fails_when_image_not_present_and_never_pulls() -> None:
    missing = CmdResult(125, "", "Unable to find image 'x' locally")
    p = fx.with_commands(fx.healthy(), docker_run=missing)
    r = docker_runtime.check(p)
    assert r.status == "fail"
    assert r.fix and f"docker pull {docker_runtime.L4T_BASE_IMAGE}" in r.fix


def test_docker_runtime_detects_a_missing_image_by_inspect_without_running_it() -> None:
    # Independent of Docker's wording: `docker image inspect` fails -> image is missing.
    p = fx.with_commands(
        fx.healthy(), docker_inspect=CmdResult(1, "", "Error: No such image")
    )
    p, calls = recording(p)
    r = docker_runtime.check(p)
    assert r.status == "fail"
    assert r.fix and f"docker pull {docker_runtime.L4T_BASE_IMAGE}" in r.fix
    assert not any(c[:2] == ["docker", "run"] for c in calls)


def test_docker_runtime_fails_when_container_cannot_see_gpu() -> None:
    p = fx.with_commands(fx.healthy(), docker_run=CmdResult(1, "", "no such device"))
    r = docker_runtime.check(p)
    assert r.status == "fail" and "gpu" in r.detail.lower() and r.fix


def test_docker_run_is_read_only_labeled_and_never_pulls() -> None:
    p, calls = recording(fx.healthy())
    docker_runtime.check(p)
    run = next(c for c in calls if c[:2] == ["docker", "run"])
    assert "--pull" in run and run[run.index("--pull") + 1] == "never"
    assert "--label" in run and run[run.index("--label") + 1] == "edgekit=1"
    assert "--rm" in run and run[run.index("--runtime") + 1] == "nvidia"
    assert docker_runtime.L4T_BASE_IMAGE in run


# --- torch_cuda --------------------------------------------------------------


def test_torch_cuda_passes() -> None:
    r = torch_cuda.check(fx.jp62_orin_nano())
    assert r.status == "pass" and "2.7.0" in r.detail and r.fix is None


def test_torch_cuda_fails_on_cpu_only_build() -> None:
    r = torch_cuda.check(fx.torch_cpu_only())
    assert r.status == "fail" and r.fix and "jetson" in r.fix.lower()


def test_torch_cuda_fails_when_not_importable() -> None:
    r = torch_cuda.check(fx.healthy(torch_info=lambda: None))
    assert r.status == "fail" and r.fix


# --- opencv_cuda -------------------------------------------------------------


def test_opencv_cuda_passes() -> None:
    r = opencv_cuda.check(fx.jp62_orin_nano())
    assert r.status == "pass" and r.fix is None


def test_opencv_cuda_fails_without_cuda() -> None:
    r = opencv_cuda.check(fx.opencv_no_cuda())
    assert r.status == "fail" and "cuda" in r.detail.lower() and r.fix


def test_opencv_cuda_fails_when_not_importable() -> None:
    assert opencv_cuda.check(fx.healthy(cv2_info=lambda: None)).status == "fail"


# --- numpy_compat ------------------------------------------------------------


def test_numpy_compat_passes_on_numpy_1() -> None:
    r = numpy_compat.check(fx.jp62_orin_nano())
    assert r.status == "pass" and "1.26.4" in r.detail


def test_numpy_compat_fails_on_numpy_2() -> None:
    r = numpy_compat.check(fx.numpy2())
    assert r.status == "fail" and "2.1.0" in r.detail and r.fix and "numpy<2" in r.fix


def test_numpy_compat_fails_when_not_importable() -> None:
    assert numpy_compat.check(fx.healthy(numpy_info=lambda: None)).status == "fail"


def test_numpy_compat_boundary_versions() -> None:
    for version, status in [
        ("1.99.0", "pass"),
        ("2.0.0", "fail"),
        ("2.0.0rc1", "fail"),
    ]:
        p = fx.healthy(numpy_info=lambda v=version: NumpyInfo(version=v))  # type: ignore[misc]
        assert numpy_compat.check(p).status == status, version


# --- trt_engine --------------------------------------------------------------


def test_trt_engine_passes_and_reports_build_time() -> None:
    r = trt_engine.check(fx.jp62_orin_nano())
    assert r.status == "pass" and "4.1 s" in r.detail


def test_trt_engine_fails_when_build_fails() -> None:
    r = trt_engine.check(fx.trt_build_fails())
    assert r.status == "fail" and "builder returned None" in r.detail and r.fix


def test_trt_engine_fails_when_tensorrt_not_importable() -> None:
    assert trt_engine.check(fx.healthy(trt_smoke_test=lambda: None)).status == "fail"


# --- check lists, probes ------------------------------------------------------


def test_host_runs_only_docker_runtime_and_container_runs_the_other_four() -> None:
    assert [c.ID for c in HOST_CHECKS] == ["docker_runtime"]
    assert [c.ID for c in CONTAINER_CHECKS] == [
        "torch_cuda", "opencv_cuda", "numpy_compat", "trt_engine",
    ]  # fmt: skip


def test_every_check_reports_its_own_id() -> None:
    for c in [*HOST_CHECKS, *CONTAINER_CHECKS]:
        assert c.check(fx.healthy()).id == c.ID


def test_importing_the_cli_does_not_import_heavy_packages() -> None:
    code = (
        "import sys, edgekit.cli;"
        "bad = {'torch','cv2','tensorrt','numpy'} & set(sys.modules);"
        "sys.exit(1 if bad else 0)"
    )
    assert (
        subprocess.run([sys.executable, "-I", "-c", code], check=False).returncode == 0
    )


def test_real_probes_fail_soft() -> None:
    p = real_probes()
    assert p.read_file("/definitely/not/a/file") is None
    assert p.run_cmd(["definitely-not-a-command-xyz"]).returncode == 127
    assert p.python_version().count(".") == 1
