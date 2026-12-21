"""trt_engine: a tiny test model builds into a TensorRT engine and runs once."""

from __future__ import annotations

from edgekit.probes import Probes
from edgekit.report import CheckResult

ID = "trt_engine"
_FIX = "install the TensorRT Python bindings that match this JetPack's TensorRT"


def check(probes: Probes) -> CheckResult:
    result = probes.trt_smoke_test()
    if result is None:
        return CheckResult(
            id=ID, status="fail", detail="tensorrt cannot be imported", fix=_FIX
        )
    if not result.ok:
        return CheckResult(
            id=ID, status="fail", detail=f"test engine failed: {result.error}", fix=_FIX
        )
    return CheckResult(
        id=ID, status="pass", detail=f"test engine built in {result.seconds:.1f} s"
    )
