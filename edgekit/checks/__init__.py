"""Doctor checks, one module per check id."""

from __future__ import annotations

from typing import Protocol

from edgekit.checks import (
    docker_runtime,
    numpy_compat,
    opencv_cuda,
    torch_cuda,
    trt_engine,
)
from edgekit.probes import Probes
from edgekit.report import CheckResult


class Check(Protocol):
    """What every check module provides."""

    ID: str

    def check(self, probes: Probes) -> CheckResult: ...


# `--target host` runs only docker_runtime (the base system has no PyTorch, OpenCV or
# TensorRT by design); container targets run the other four.
HOST_CHECKS: list[Check] = [docker_runtime]
CONTAINER_CHECKS: list[Check] = [torch_cuda, opencv_cuda, numpy_compat, trt_engine]

__all__ = ["CONTAINER_CHECKS", "HOST_CHECKS", "Check"]
