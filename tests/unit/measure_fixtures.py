"""Compact builders for bench and eval reports, shared by the decision tests."""

from edgekit.deploy_config import DeployConfig
from edgekit.report import (
    BenchEngine,
    BenchReport,
    BenchRun,
    EvalEngine,
    EvalReport,
    LatencyStats,
    MapScore,
    SystemInfo,
    Temperature,
)

REFERENCE_MAP = 40.0

SYSTEM = SystemInfo(
    device="Jetson Orin Nano",
    device_family="orin",
    supported=True,
    l4t="36.4.3",
    jetpack="6.2",
    cuda="12.6",
    tensorrt="10.3",
    python="3.10",
)


def config(**changes: object) -> DeployConfig:
    base = DeployConfig.from_template(
        model="m", model_license="MIT", model_source="name"
    )
    return base.model_copy(update=changes)


def _stats(p99: float) -> LatencyStats:
    return LatencyStats(
        p50=p99 / 2, p90=p99 * 0.9, p99=p99, mean=p99 / 2, std=0.1, throughput_fps=50
    )


def run(clocks: str, p99: float, throttled: bool = False) -> BenchRun:
    return BenchRun.model_validate(
        {
            "clocks": clocks,
            "model_only": _stats(p99),
            "end_to_end": _stats(p99 + 5),
            "throttled": throttled,
            "temperature_c": Temperature(start=40, end=55),
        }
    )


def bench_engine(
    path: str,
    locked: float | None = None,
    default: float | None = None,
    throttled: tuple[str, ...] = (),
) -> BenchEngine:
    """An ok engine with the given p99 per clocks condition (None = no such run)."""
    runs = [
        run(c, p, c in throttled)
        for c, p in (("locked", locked), ("default", default))
        if p is not None
    ]
    return BenchEngine(engine=path, status="ok", power_mode="MAXN", runs=runs)


def bench_failed(path: str, error: str = "engine failed to run") -> BenchEngine:
    return BenchEngine(engine=path, status="failed", error=error)


def bench_of(*engines: BenchEngine) -> BenchReport:
    return BenchReport(
        timestamp="2027-01-10T14:02:00Z",
        system=SYSTEM,
        engines=list(engines),
        result="pass",
    )


def eval_engine(path: str, map50_95: float) -> EvalEngine:
    return EvalEngine(
        engine=path,
        status="ok",
        map=MapScore(map50_95=map50_95, map50=map50_95 + 15),
        drop=REFERENCE_MAP - map50_95,
    )


def eval_failed(path: str, error: str = "bad output") -> EvalEngine:
    return EvalEngine(engine=path, status="failed", error=error)


def eval_of(*engines: EvalEngine) -> EvalReport:
    return EvalReport(
        timestamp="2027-01-10T14:05:00Z",
        val_data_hash="sha256:aaaa",
        classes=["person", "car"],
        reference=MapScore(map50_95=REFERENCE_MAP, map50=REFERENCE_MAP + 15),
        engines=list(engines),
        result="pass",
    )
