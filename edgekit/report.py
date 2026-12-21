"""Report models for `doctor`. Shape follows SPEC.md, section "doctor"; do not change it
without an explicit instruction (report formats are contracts)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SystemInfo(BaseModel):
    device: str
    device_family: str
    supported: bool
    l4t: str
    jetpack: str
    cuda: str
    tensorrt: str
    python: str


class CheckResult(BaseModel):
    id: str
    status: Literal["pass", "fail"]
    detail: str
    fix: str | None = None


class ReportWarning(BaseModel):
    id: str
    message: str


class DoctorReport(BaseModel):
    timestamp: str
    target: str
    system: SystemInfo
    checks: list[CheckResult]
    warnings: list[ReportWarning] = Field(default_factory=list)
    result: Literal["pass", "fail"]

    def to_json(self) -> str:
        # `fix` is the only optional field, so exclude_none drops nothing else.
        return self.model_dump_json(indent=2, exclude_none=True)


def utc_now_iso() -> str:
    """UTC time to the second with a Z suffix, as in SPEC's example."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
