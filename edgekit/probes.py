"""Probes: the only way checks and device detection read the system.

Checks never read files or import torch/cv2/tensorrt themselves; they call a
probe. Tests replace the probes with fakes, so all logic runs without a Jetson.
"""

from __future__ import annotations

import subprocess
import sys
import time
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


# --- real probes -------------------------------------------------------------
# Heavy packages are imported only inside these functions, so the tool itself never
# needs them installed on the base system. UNCONFIRMED on hardware: none of the
# torch / cv2 / tensorrt probes can run on a machine without them.

_CMD_TIMEOUT_S = 120


def _read_file(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _run_cmd(cmd: Sequence[str]) -> CmdResult:
    try:
        p = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=_CMD_TIMEOUT_S,
            check=False,
        )
    except FileNotFoundError:
        return CmdResult(127, "", f"{cmd[0]}: command not found")
    except subprocess.TimeoutExpired:
        return CmdResult(124, "", f"{cmd[0]}: timed out after {_CMD_TIMEOUT_S} s")
    except OSError as exc:
        return CmdResult(126, "", f"{cmd[0]}: {exc}")
    return CmdResult(p.returncode, p.stdout, p.stderr)


def _python_version() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def _torch_info() -> TorchInfo | None:
    try:
        import torch
    except ImportError:
        return None
    return TorchInfo(
        version=str(torch.__version__), cuda_available=bool(torch.cuda.is_available())
    )


def _cv2_info() -> OpenCvInfo | None:
    try:
        import cv2
    except ImportError:
        return None
    try:
        cuda_enabled = bool(cv2.cuda.getCudaEnabledDeviceCount() > 0)
    except (AttributeError, cv2.error):
        cuda_enabled = False  # built without the cuda module
    return OpenCvInfo(version=str(cv2.__version__), cuda_enabled=cuda_enabled)


def _numpy_info() -> NumpyInfo | None:
    try:
        import numpy
    except ImportError:
        return None
    return NumpyInfo(version=str(numpy.__version__))


def _trt_smoke_test() -> TrtResult | None:
    """Build a tiny one-layer network into an engine and run it once (TensorRT 10 API;
    device buffers come from PyTorch, which the container has)."""
    try:
        import tensorrt as trt
    except ImportError:
        return None
    try:
        import torch

        started = time.perf_counter()
        logger = trt.Logger(trt.Logger.WARNING)
        builder = trt.Builder(logger)
        network = builder.create_network(0)
        x = network.add_input("x", trt.float32, (1, 3, 8, 8))
        neg = network.add_unary(x, trt.UnaryOperation.NEG)
        neg.get_output(0).name = "y"
        network.mark_output(neg.get_output(0))
        blob = builder.build_serialized_network(
            network, builder.create_builder_config()
        )
        if blob is None:
            return TrtResult(ok=False, error="builder returned None")
        seconds = time.perf_counter() - started

        engine = trt.Runtime(logger).deserialize_cuda_engine(blob)
        context = engine.create_execution_context()
        src = torch.ones(1, 3, 8, 8, device="cuda")
        dst = torch.zeros_like(src)
        context.set_tensor_address("x", src.data_ptr())
        context.set_tensor_address("y", dst.data_ptr())
        stream = torch.cuda.Stream()
        launched = context.execute_async_v3(stream.cuda_stream)
        stream.synchronize()
        if not launched or not bool((dst == -1).all()):
            return TrtResult(ok=False, error="engine ran but gave a wrong result")
        return TrtResult(ok=True, seconds=seconds)
    except Exception as exc:  # noqa: BLE001  any failure is the check's answer, not a crash
        return TrtResult(ok=False, error=f"{type(exc).__name__}: {exc}")


def real_probes() -> Probes:
    return Probes(
        read_file=_read_file,
        run_cmd=_run_cmd,
        python_version=_python_version,
        torch_info=_torch_info,
        cv2_info=_cv2_info,
        numpy_info=_numpy_info,
        trt_smoke_test=_trt_smoke_test,
    )
