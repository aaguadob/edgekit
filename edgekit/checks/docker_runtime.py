"""docker_runtime (base system only): Docker can start a container with the NVIDIA
runtime that sees the GPU. Read-only: the test image is never pulled."""

from __future__ import annotations

import json

from edgekit.probes import Probes
from edgekit.report import CheckResult

ID = "docker_runtime"

# UNCONFIRMED on hardware: image tag, and which device node proves the GPU is visible
# (/dev/nvhost-gpu on JetPack 5; JetPack 6 may use /dev/nvgpu/igpu0/ctrl). Either passes.
L4T_BASE_IMAGE = "nvcr.io/nvidia/l4t-base:r36.2.0"
GPU_DEVICE_TEST = "test -e /dev/nvhost-gpu -o -e /dev/nvgpu/igpu0/ctrl"


def _fail(detail: str, fix: str) -> CheckResult:
    return CheckResult(id=ID, status="fail", detail=detail, fix=fix)


def _missing_image() -> CheckResult:
    return _fail(
        f"test image {L4T_BASE_IMAGE} is not present locally (doctor never pulls)",
        f"run: docker pull {L4T_BASE_IMAGE}",
    )


def check(probes: Probes) -> CheckResult:
    info = probes.run_cmd(["docker", "info", "--format", "{{json .Runtimes}}"])
    if info.returncode == 127:
        return _fail(
            "docker is not installed",
            "install Docker with the NVIDIA container runtime",
        )
    if info.returncode != 0:
        return _fail(
            f"docker info failed: {info.stderr.strip() or 'no output'}",
            "start the Docker daemon and make sure your user may talk to it",
        )
    try:
        runtimes = json.loads(info.stdout)
    except ValueError:
        runtimes = {}
    if "nvidia" not in runtimes:
        return _fail(
            "docker has no 'nvidia' runtime",
            "install nvidia-container-toolkit, register the nvidia runtime with Docker, "
            "and restart Docker",
        )

    # Read-only: is the test image already here? Decided by the exit code, not by Docker's
    # wording (which differs once --pull never is set; UNCONFIRMED on hardware).
    if probes.run_cmd(["docker", "image", "inspect", L4T_BASE_IMAGE]).returncode != 0:
        return _missing_image()

    run = probes.run_cmd(
        [
            "docker", "run", "--rm", "--pull", "never", "--label", "edgekit=1",
            "--runtime", "nvidia", L4T_BASE_IMAGE, "sh", "-c", GPU_DEVICE_TEST,
        ]
    )  # fmt: skip
    if run.returncode == 0:
        return CheckResult(
            id=ID,
            status="pass",
            detail="nvidia runtime present, container sees the GPU",
        )
    if "Unable to find image" in run.stderr or "No such image" in run.stderr:
        return _missing_image()  # fallback if the image vanished between the two calls
    return _fail(
        f"container started but cannot see the GPU: {run.stderr.strip() or 'exit ' + str(run.returncode)}",
        "check that nvidia is Docker's runtime and that JetPack's GPU drivers are installed",
    )
