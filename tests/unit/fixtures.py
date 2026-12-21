"""Fake environments for doctor tests.

Every file content and command output here follows the documented format of the
real thing but is NOT YET CONFIRMED on real hardware. When the Jetson arrives,
replace these with saved real outputs and rerun the tests.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from edgekit.probes import (
    CmdResult,
    NumpyInfo,
    OpenCvInfo,
    Probes,
    TorchInfo,
    TrtResult,
)

# Not yet confirmed on real hardware: device-tree model ends with a NUL byte.
MODEL_ORIN_NANO = "NVIDIA Jetson Orin Nano Developer Kit\x00"
MODEL_XAVIER = "NVIDIA Jetson AGX Xavier\x00"
# Not yet confirmed on real hardware: documented /etc/nv_tegra_release format.
TEGRA_JP62 = (
    "# R36 (release), REVISION: 4.3, GCID: 38968081, BOARD: generic, "
    "EABI: aarch64, DATE: Wed Jan  8 01:49:37 UTC 2025\n"
)
TEGRA_UNMAPPED = (
    "# R36 (release), REVISION: 9.9, GCID: 0, BOARD: generic, EABI: aarch64\n"
)
TEGRA_JP5 = "# R35 (release), REVISION: 4.1, GCID: 0, BOARD: t186ref, EABI: aarch64\n"
# Not yet confirmed on real hardware: documented CUDA version.json.
CUDA_JSON = '{"cuda": {"name": "CUDA SDK", "version": "12.6.68"}}'
# Not yet confirmed on real hardware: `dpkg-query -W -f='${Version}' tensorrt`.
TENSORRT_DPKG = "10.3.0.30-1+cuda12.5"
# Not yet confirmed on real hardware: the message of `docker run --pull never` for a
# missing image is unknown (Docker may print "No such image", not "Unable to find image"),
# so the check relies on `docker image inspect` first. See docker_runtime.py.
# Not yet confirmed on real hardware: `docker info --format '{{json .Runtimes}}'`.
DOCKER_INFO_NVIDIA = (
    '{"nvidia":{"path":"nvidia-container-runtime"},"runc":{"path":"runc"}}'
)
DOCKER_INFO_RUNC_ONLY = '{"runc":{"path":"runc"}}'


class FakeEnv:
    """Builds Probes from plain data, so a fixture is a few readable lines."""

    def __init__(
        self,
        files: dict[str, str],
        commands: dict[tuple[str, ...], CmdResult],
        probes: Probes,
    ) -> None:
        self.files = files
        self.commands = commands
        self.probes = probes


def _run(commands: dict[tuple[str, ...], CmdResult]):  # type: ignore[no-untyped-def]
    def run_cmd(cmd: Sequence[str]) -> CmdResult:
        # Longest registered prefix wins, so `docker run ...` need not be spelled out.
        for n in range(len(cmd), 0, -1):
            hit = commands.get(tuple(cmd[:n]))
            if hit is not None:
                return hit
        return CmdResult(returncode=127)

    return run_cmd


def healthy(**overrides: object) -> Probes:
    """A healthy JetPack 6.2 Orin Nano: every check passes."""
    files = {
        "/proc/device-tree/model": MODEL_ORIN_NANO,
        "/etc/nv_tegra_release": TEGRA_JP62,
        "/usr/local/cuda/version.json": CUDA_JSON,
    }
    commands = {
        ("dpkg-query", "-W", "-f=${Version}", "tensorrt"): CmdResult(0, TENSORRT_DPKG),
        ("docker", "info", "--format", "{{json .Runtimes}}"): CmdResult(
            0, DOCKER_INFO_NVIDIA
        ),
        ("docker", "image", "inspect"): CmdResult(0, "[{}]"),
        ("docker", "run"): CmdResult(0, "/dev/nvhost-gpu\n"),
    }
    probes = Probes(
        read_file=lambda path: files.get(path),
        run_cmd=_run(commands),
        python_version=lambda: "3.10",
        torch_info=lambda: TorchInfo(version="2.7.0", cuda_available=True),
        cv2_info=lambda: OpenCvInfo(version="4.11.0", cuda_enabled=True),
        numpy_info=lambda: NumpyInfo(version="1.26.4"),
        trt_smoke_test=lambda: TrtResult(ok=True, seconds=4.1),
    )
    return replace(probes, **overrides)  # type: ignore[arg-type]


def with_files(base: Probes, **changes: str | None) -> Probes:
    """base, but with some files replaced or (None) removed. Keys use '__' for '/'."""
    paths = {
        "model": "/proc/device-tree/model",
        "tegra": "/etc/nv_tegra_release",
        "cuda": "/usr/local/cuda/version.json",
    }
    over = {paths[k]: v for k, v in changes.items()}
    return replace(
        base, read_file=lambda p: over[p] if p in over else base.read_file(p)
    )


def with_commands(base: Probes, **changes: CmdResult) -> Probes:
    """base, but with some commands replaced. Keys: docker_info, docker_inspect, docker_run, dpkg."""
    keys = {
        "docker_info": ("docker", "info", "--format", "{{json .Runtimes}}"),
        "docker_inspect": ("docker", "image", "inspect"),
        "docker_run": ("docker", "run"),
        "dpkg": ("dpkg-query", "-W", "-f=${Version}", "tensorrt"),
    }
    over = {keys[k]: v for k, v in changes.items()}
    return replace(base, run_cmd=lambda c: _lookup(over, base, c))


def _lookup(
    over: dict[tuple[str, ...], CmdResult], base: Probes, cmd: Sequence[str]
) -> CmdResult:
    for n in range(len(cmd), 0, -1):
        hit = over.get(tuple(cmd[:n]))
        if hit is not None:
            return hit
    return base.run_cmd(cmd)


# --- the named fixtures from the task ---------------------------------------


def jp62_orin_nano() -> Probes:
    return healthy()


def numpy2() -> Probes:
    return healthy(numpy_info=lambda: NumpyInfo(version="2.1.0"))


def torch_cpu_only() -> Probes:
    return healthy(torch_info=lambda: TorchInfo(version="2.7.0", cuda_available=False))


def opencv_no_cuda() -> Probes:
    return healthy(cv2_info=lambda: OpenCvInfo(version="4.11.0", cuda_enabled=False))


def trt_build_fails() -> Probes:
    return healthy(
        trt_smoke_test=lambda: TrtResult(ok=False, error="builder returned None")
    )


def docker_no_nvidia_runtime() -> Probes:
    return with_commands(healthy(), docker_info=CmdResult(0, DOCKER_INFO_RUNC_ONLY))


def unsupported_device() -> Probes:
    return with_files(healthy(), model=MODEL_XAVIER, tegra=TEGRA_JP5)
