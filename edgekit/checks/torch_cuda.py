"""torch_cuda: PyTorch imports and can use the GPU."""

from __future__ import annotations

from edgekit.probes import Probes
from edgekit.report import CheckResult

ID = "torch_cuda"
_FIX = (
    "install NVIDIA's Jetson PyTorch build for this JetPack, not the generic PyPI "
    "aarch64 wheel (CPU-only); see registry entry"
)


def check(probes: Probes) -> CheckResult:
    info = probes.torch_info()
    if info is None:
        return CheckResult(
            id=ID, status="fail", detail="torch cannot be imported", fix=_FIX
        )
    if not info.cuda_available:
        return CheckResult(
            id=ID,
            status="fail",
            detail=f"torch {info.version}, cuda not available",
            fix=_FIX,
        )
    return CheckResult(
        id=ID, status="pass", detail=f"torch {info.version}, cuda available"
    )
