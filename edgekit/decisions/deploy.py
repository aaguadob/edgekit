"""The deploy decision. See SPEC.md, section "deploy".

Pure: it reads a DeployConfig and the bench and eval reports and returns a decision.
Every engine gets a status and every reason it failed, so a refusal can explain itself.

Objective: among engines that meet the limits, the most accurate one; engines within
`noise.acc_margin` mAP50-95 points of the best count as equally accurate and the lowest
p99 decides among them, then the engine path. The latency limit keeps a safety margin:
p99 <= latency_target_ms * (1 - noise.latency_margin).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal

from edgekit.decisions import exceeds, within
from edgekit.deploy_config import DeployConfig
from edgekit.report import BenchEngine, BenchReport, BenchRun, EvalEngine, EvalReport

THROTTLED_REASON = "measurement invalid: thermal throttling"


@dataclass(frozen=True)
class EngineVerdict:
    engine: str
    status: Literal["chosen", "pass", "fail"]
    reasons: list[str] = field(default_factory=list)
    p99_ms: float | None = None  # model-only, production clocks
    map50_95: float | None = None
    acc_drop: float | None = None


@dataclass(frozen=True)
class DeployDecision:
    chosen: str | None  # None = refused
    engines: list[EngineVerdict]  # sorted by engine path


def latency_limit(config: DeployConfig) -> float:
    """The p99 an engine must not exceed: the target minus its safety margin."""
    return config.latency_target_ms * (1 - config.noise.latency_margin)


def _production_run(engine: BenchEngine, clocks: str) -> BenchRun | None:
    return next((r for r in engine.runs or [] if r.clocks == clocks), None)


def _judge(
    path: str,
    config: DeployConfig,
    bench: BenchEngine | None,
    ev: EvalEngine | None,
) -> EngineVerdict:
    reasons: list[str] = []
    run: BenchRun | None = None
    if bench is None:
        reasons.append("missing measurement: not in the bench report")
    elif bench.status == "failed":
        reasons.append(f"missing measurement: bench failed ({bench.error})")
    else:
        run = _production_run(bench, config.production_clocks)
        if run is None:
            reasons.append(
                f"missing measurement: no {config.production_clocks}-clocks bench run"
            )
        elif run.throttled:
            reasons.append(THROTTLED_REASON)
    if ev is None:
        reasons.append("missing measurement: not in the eval report")
    elif ev.status == "failed":
        reasons.append(f"missing measurement: eval failed ({ev.error})")

    p99 = run.model_only.p99 if run is not None else None
    drop = ev.drop if ev is not None else None
    map50_95 = ev.map.map50_95 if ev is not None and ev.map is not None else None
    if drop is not None and exceeds(drop, config.max_acc_drop):
        reasons.append(
            f"accuracy drop {drop:g} points is above max_acc_drop {config.max_acc_drop:g}"
        )
    limit = latency_limit(config)
    if (
        run is not None
        and not run.throttled
        and p99 is not None
        and exceeds(p99, limit)
    ):
        reasons.append(
            f"p99 latency {p99:g} ms is above the limit {limit:g} ms "
            f"(latency_target_ms {config.latency_target_ms:g} x (1 - latency_margin "
            f"{config.noise.latency_margin:g}))"
        )
    return EngineVerdict(
        engine=path,
        status="fail" if reasons else "pass",
        reasons=reasons,
        p99_ms=p99,
        map50_95=map50_95,
        acc_drop=drop,
    )


def decide_deploy(
    config: DeployConfig, bench: BenchReport, eval_: EvalReport
) -> DeployDecision:
    bench_by = {e.engine: e for e in bench.engines}
    eval_by = {e.engine: e for e in eval_.engines}
    verdicts = [
        _judge(path, config, bench_by.get(path), eval_by.get(path))
        for path in sorted(bench_by.keys() | eval_by.keys())
    ]
    passing = [v for v in verdicts if v.status == "pass"]
    if not passing:
        return DeployDecision(chosen=None, engines=verdicts)
    # the most accurate engine; those within acc_margin of it are equally accurate, and
    # among them the lowest p99, then the engine path
    top = max(v.map50_95 or 0.0 for v in passing)
    # same form as clean's "clearly better": top - map > acc_margin
    equally_accurate = [
        v for v in passing if within(top - (v.map50_95 or 0.0), config.noise.acc_margin)
    ]
    best = min(equally_accurate, key=lambda v: (v.p99_ms or 0.0, v.engine))
    return DeployDecision(
        chosen=best.engine,
        engines=[replace(v, status="chosen") if v is best else v for v in verdicts],
    )
