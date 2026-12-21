"""Probes: the only way checks and device detection read the system.

Checks never read files or import torch/cv2/tensorrt themselves; they call a
probe. Tests replace the probes with fakes, so all logic runs without a Jetson.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class CmdResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class TorchInfo:
    version: str
    cuda_available: bool


@dataclass(frozen=True)
class OpenCvInfo:
    version: str
    cuda_enabled: bool


@dataclass(frozen=True)
class NumpyInfo:
    version: str


@dataclass(frozen=True)
class TrtResult:
    ok: bool
    seconds: float = 0.0
    error: str = ""


@dataclass(frozen=True)
class Probes:
    # Returns the file's text, or None when the file does not exist.
    read_file: Callable[[str], str | None]
    # Runs a command; returncode 127 and empty output when it is not installed.
    run_cmd: Callable[[Sequence[str]], CmdResult]
    python_version: Callable[[], str]
    # The three below return None when the package cannot be imported.
    torch_info: Callable[[], TorchInfo | None]
    cv2_info: Callable[[], OpenCvInfo | None]
    numpy_info: Callable[[], NumpyInfo | None]
    trt_smoke_test: Callable[[], TrtResult | None]
