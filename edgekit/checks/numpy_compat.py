"""numpy_compat: the NumPy version is compatible with OpenCV and PyTorch.

Rule: NumPy 2 and later breaks the Jetson OpenCV/PyTorch builds, so only 1.x passes.
"""

from __future__ import annotations

import re

from edgekit.probes import Probes
from edgekit.report import CheckResult

ID = "numpy_compat"
_FIX = "pin numpy<2 (for example numpy==1.26.4) in the image"


def check(probes: Probes) -> CheckResult:
    info = probes.numpy_info()
    if info is None:
        return CheckResult(
            id=ID, status="fail", detail="numpy cannot be imported", fix=_FIX
        )
    m = re.match(r"(\d+)", info.version)
    if m is None or int(m.group(1)) >= 2:
        return CheckResult(
            id=ID,
            status="fail",
            detail=f"numpy {info.version} is not a 1.x release",
            fix=_FIX,
        )
    return CheckResult(id=ID, status="pass", detail=f"numpy {info.version}")
