"""Report models for `doctor`, `init`, `bench` and `eval`. Shapes follow SPEC.md; do not change
them without an explicit instruction (report formats are contracts)."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class InitModel(BaseModel):
    source: Literal["file", "name"]
    value: str


class InitReport(BaseModel):
    """reports/init.json, written inside the new project. Same conventions as doctor:
    timestamp, warnings list ({id, message}), result. `created` lists every path init
    wrote (with --force, files it rewrote), relative to the project folder."""

    timestamp: str
    project: str
    model: InitModel
    created: list[str]
    warnings: list[ReportWarning] = Field(default_factory=list)
    result: Literal["pass", "fail"]

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)


# --- bench.json ------------------------------------------------------------------------


class LatencyStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p50: float = Field(ge=0, allow_inf_nan=False)
    p90: float = Field(ge=0, allow_inf_nan=False)
    p99: float = Field(ge=0, allow_inf_nan=False)
    mean: float = Field(ge=0, allow_inf_nan=False)
    std: float = Field(ge=0, allow_inf_nan=False)
    throughput_fps: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _percentiles_ascend(self) -> LatencyStats:
        if not self.p50 <= self.p90 <= self.p99:
            raise ValueError("p50 <= p90 <= p99 must hold")
        return self


class Temperature(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(allow_inf_nan=False)
    end: float = Field(allow_inf_nan=False)


class BenchRun(BaseModel):
    """One measurement of one engine under one clocks condition."""

    model_config = ConfigDict(extra="forbid")

    clocks: Literal["locked", "default"]
    model_only: LatencyStats
    end_to_end: LatencyStats
    throttled: bool
    temperature_c: Temperature


class BenchEngine(BaseModel):
    """status ok: power_mode and 1-2 runs (at most one per clocks condition).
    status failed: only an error."""

    model_config = ConfigDict(extra="forbid")

    engine: str = Field(min_length=1)
    status: Literal["ok", "failed"]
    power_mode: str | None = None
    runs: list[BenchRun] | None = None
    error: str | None = None

    @model_validator(mode="after")
    def _shape_matches_status(self) -> BenchEngine:
        if self.status == "ok":
            if not self.power_mode:
                raise ValueError("an ok engine needs power_mode")
            if not self.runs:
                raise ValueError("an ok engine needs runs")
            if len({r.clocks for r in self.runs}) != len(self.runs):
                raise ValueError("runs: at most one per clocks condition")
            if self.error is not None:
                raise ValueError("an ok engine cannot carry an error")
        else:
            if not self.error:
                raise ValueError("a failed engine needs an error")
            if self.runs is not None or self.power_mode is not None:
                raise ValueError("a failed engine cannot carry runs or power_mode")
        return self


def _no_duplicate_engines(engines: list[BenchEngine] | list[EvalEngine]) -> None:
    paths = [e.engine for e in engines]
    dupes = sorted({p for p in paths if paths.count(p) > 1})
    if dupes:
        raise ValueError(f"engine listed more than once: {dupes}")


class BenchReport(BaseModel):
    """reports/bench.json."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    system: SystemInfo
    engines: list[BenchEngine]
    warnings: list[ReportWarning] = Field(default_factory=list)
    result: Literal["pass", "fail"]

    @model_validator(mode="after")
    def _unique_engines(self) -> BenchReport:
        _no_duplicate_engines(self.engines)
        return self

    def to_json(self) -> str:
        return self.model_dump_json(indent=2, exclude_none=True)


# --- eval.json -------------------------------------------------------------------------


class MapScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    map50_95: float = Field(ge=0, le=100, allow_inf_nan=False)
    map50: float = Field(ge=0, le=100, allow_inf_nan=False)


class EvalEngine(BaseModel):
    """status ok: map and drop (mAP50-95 points versus the reference; negative when the
    engine beats it). status failed: only an error."""

    model_config = ConfigDict(extra="forbid")

    engine: str = Field(min_length=1)
    status: Literal["ok", "failed"]
    map: MapScore | None = None
    drop: float | None = Field(default=None, allow_inf_nan=False)
    error: str | None = None

    @model_validator(mode="after")
    def _shape_matches_status(self) -> EvalEngine:
        if self.status == "ok":
            if self.map is None or self.drop is None:
                raise ValueError("an ok engine needs map and drop")
            if self.error is not None:
                raise ValueError("an ok engine cannot carry an error")
        else:
            if not self.error:
                raise ValueError("a failed engine needs an error")
            if self.map is not None or self.drop is not None:
                raise ValueError("a failed engine cannot carry map or drop")
        return self


class EvalReport(BaseModel):
    """reports/eval.json."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    val_data_hash: str = Field(min_length=1)  # content hash of the validation data
    classes: list[str] = Field(min_length=1)
    reference: MapScore
    engines: list[EvalEngine]
    warnings: list[ReportWarning] = Field(default_factory=list)
    result: Literal["pass", "fail"]

    @model_validator(mode="after")
    def _consistent(self) -> EvalReport:
        _no_duplicate_engines(self.engines)
        if any(not c for c in self.classes) or len(set(self.classes)) != len(
            self.classes
        ):
            raise ValueError("classes must be non-empty and unique")
        for e in self.engines:
            if e.map is not None and e.drop is not None:
                expected = self.reference.map50_95 - e.map.map50_95
                if not math.isclose(e.drop, expected, abs_tol=1e-6):
                    raise ValueError(
                        f"{e.engine}: drop {e.drop} does not match reference - engine mAP50-95 ({expected:.6g})"
                    )
        return self

    def to_json(self) -> str:
        return self.model_dump_json(indent=2, exclude_none=True)
