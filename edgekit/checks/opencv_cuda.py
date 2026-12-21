"""opencv_cuda: OpenCV imports and is built with CUDA."""

from __future__ import annotations

from edgekit.probes import Probes
from edgekit.report import CheckResult

ID = "opencv_cuda"
_FIX = "use an OpenCV build with CUDA; see registry entry"


def check(probes: Probes) -> CheckResult:
    info = probes.cv2_info()
    if info is None:
        return CheckResult(
            id=ID, status="fail", detail="cv2 cannot be imported", fix=_FIX
        )
    if not info.cuda_enabled:
        return CheckResult(
            id=ID,
            status="fail",
            detail=f"cv2 {info.version} built without CUDA",
            fix=_FIX,
        )
    return CheckResult(
        id=ID, status="pass", detail=f"cv2 {info.version}, built with CUDA"
    )
