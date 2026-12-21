"""Properties that must hold for any generated input (task 03)."""

import random
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import Phase, given, settings
from hypothesis import strategies as st
from measure_fixtures import (
    bench_engine,
    bench_failed,
    bench_of,
    config,
    eval_engine,
    eval_failed,
    eval_of,
)

import edgekit.decisions.clean as clean_module
from edgekit.decisions.clean import (
    CleanRun,
    CleanVerdict,
    EngineRecord,
    decide_clean,
    group_key,
)
from edgekit.decisions.deploy import decide_deploy
from edgekit.deploy_config import CleanConfig, NoiseConfig
from edgekit.report import BenchEngine, EvalEngine

EPS = 1e-9  # the oracles write the rules out literally, with an absolute tolerance


def oracle_dominates(
    b_p99: float, b_map: float, a_p99: float, a_map: float, m: NoiseConfig
) -> bool:
    """SPEC: at least as fast and as accurate, and clearly better on one (latency lower
    by more than latency_margin of the slower, or mAP higher by more than acc_margin).
    Written in a different algebraic form from the implementation on purpose."""
    return (
        b_p99 <= a_p99
        and b_map >= a_map
        and (
            b_p99 < a_p99 * (1 - m.latency_margin) - EPS
            or b_map > a_map + m.acc_margin + EPS
        )
    )


# Values are chosen to land exactly on limits and margins (targets 8, 10, 15, 25 with
# margins 0.05 and 0.2 give limits 7.6, 9.5, 14.25, 23.75, 6.4, 8, 12, 20; mAP pairs 0.2
# apart), because that is where float rounding bites: 40.0 - 39.8 is 0.2000000000000028.
P99S = [5.0, 6.0, 6.4, 7.6, 8.0, 9.5, 10.0, 10.4, 12.0, 14.25, 20.0, 23.75]
MAPS = [38.0, 39.0, 39.8, 40.0, 40.2, 40.4, 41.0]
CLOCKS = st.sampled_from(["locked", "default"])


def clean_records(throttle: float = 0.15) -> st.SearchStrategy[list[EngineRecord]]:
    """Few distinct values per attribute, so groups collide and ties happen."""

    @st.composite
    def one(draw: st.DrawFn, path: str) -> EngineRecord:
        runs = tuple(
            CleanRun(c, draw(st.sampled_from(P99S)), draw(st.floats(0, 1)) < throttle)  # type: ignore[arg-type]
            for c in ("locked", "default")
            if draw(st.booleans())
        )
        # three groups (each differs from the first in at least one grouping field), so
        # that engines usually share a group and domination really happens
        tensorrt, val_hash, classes, power, imgsz = draw(
            st.sampled_from(
                [
                    ("10.3", "h1", ("a",), "MAXN", 640),
                    ("10.3", "h1", ("a",), "MAXN", 640),
                    ("10.4", "h1", ("a",), "MAXN", 640),
                    ("10.3", "h2", ("a", "b"), "15W", 320),
                ]
            )
        )
        return EngineRecord(
            engine=path,
            device="Jetson Orin Nano",
            tensorrt=tensorrt,
            val_hash=val_hash,
            classes=classes,
            power_mode=power,
            fixed={"imgsz": imgsz},
            runs=runs,
            map50_95=draw(st.sampled_from([None, *MAPS])),
            chosen=draw(st.floats(0, 1)) < 0.2,
        )

    return st.integers(0, 9).flatmap(
        lambda n: st.tuples(*[one(f"engines/e{i}.engine") for i in range(n)]).map(list)
    )


MARGINS = st.builds(
    NoiseConfig,
    latency_margin=st.sampled_from([0.0, 0.05, 0.2]),
    acc_margin=st.sampled_from([0.0, 0.2, 1.0]),
)


def check_clean(
    records: list[EngineRecord],
    out: list[CleanVerdict],
    margins: NoiseConfig,
    clocks: str,
    rule: Callable[..., bool] = oracle_dominates,
) -> None:
    by_path = {r.engine: r for r in records}
    verdict = {v.engine: v for v in out}
    assert set(verdict) == set(by_path)

    def measured(r: EngineRecord) -> tuple[float, float] | None:
        run = next((x for x in r.runs if x.clocks == clocks), None)
        if run is None or run.throttled or r.map50_95 is None:
            return None
        return run.p99_ms, r.map50_95

    for v in out:
        r = by_path[v.engine]
        if v.action == "keep":
            continue
        # 1. never deleted: chosen, missing a report or run, throttled
        assert not r.chosen, f"{v.engine}: chosen engine deleted"
        m = measured(r)
        assert m is not None, f"{v.engine}: deleted without a valid measurement"
        # 3. names a kept engine that really dominates it
        assert v.dominated_by is not None
        d = by_path[v.dominated_by]
        assert verdict[d.engine].action == "keep", "dominator is itself deleted"
        assert group_key(d) == group_key(r), "dominator is in another group"
        dm = measured(d)
        assert dm is not None, "dominator has no valid measurement"
        assert rule(dm[0], dm[1], m[0], m[1], margins), "named engine does not dominate"

    # 2. every non-empty group keeps at least one engine
    groups: dict[str, list[str]] = {}
    for r in records:
        groups.setdefault(group_key(r), []).append(r.engine)
    for members in groups.values():
        assert any(verdict[p].action == "keep" for p in members)


@settings(max_examples=400)
@given(clean_records(), MARGINS, CLOCKS)
def test_clean_never_deletes_chosen_unmeasured_or_unfair_and_names_a_real_dominator(
    records: list[EngineRecord], margins: NoiseConfig, clocks: Any
) -> None:
    check_clean(
        records, decide_clean(records, CleanConfig(), margins, clocks), margins, clocks
    )


@given(clean_records(throttle=0.7), MARGINS, CLOCKS)
def test_clean_never_deletes_a_throttled_engine(
    records: list[EngineRecord], margins: NoiseConfig, clocks: Any
) -> None:
    out = {v.engine: v for v in decide_clean(records, CleanConfig(), margins, clocks)}
    for r in records:
        run = next((x for x in r.runs if x.clocks == clocks), None)
        if run is not None and run.throttled:
            assert out[r.engine].action == "keep"
    # and a throttled engine is never the named dominator
    throttled = {
        r.engine
        for r in records
        if any(x.clocks == clocks and x.throttled for x in r.runs)
    }
    assert not any(v.dominated_by in throttled for v in out.values())


@given(clean_records(), MARGINS, CLOCKS, st.randoms(use_true_random=False))
def test_clean_does_not_depend_on_input_order(
    records: list[EngineRecord], margins: NoiseConfig, clocks: Any, rnd: random.Random
) -> None:
    shuffled = list(records)
    rnd.shuffle(shuffled)
    assert decide_clean(records, CleanConfig(), margins, clocks) == decide_clean(
        shuffled, CleanConfig(), margins, clocks
    )


def test_the_property_checker_catches_a_broken_dominance_rule() -> None:
    """Must-fail: a rule that ignores accuracy deletes engines that are not dominated, and
    check_clean must notice."""

    def broken(
        b_p99: float, b_map: float, a_p99: float, a_map: float, m: NoiseConfig
    ) -> bool:
        return b_p99 < a_p99

    @given(clean_records(), MARGINS, CLOCKS)
    # no shrinking: we only need to see a failure
    @settings(max_examples=300, phases=[Phase.generate])
    def run(records: list[EngineRecord], margins: NoiseConfig, clocks: Any) -> None:
        # replace the rule inside decide_clean; check_clean keeps its own oracle
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(clean_module, "dominates", broken)
            out = decide_clean(records, CleanConfig(), margins, clocks)
        check_clean(records, out, margins, clocks)

    with pytest.raises(AssertionError):
        run()


# --- deploy ---------------------------------------------------------------------------------


@st.composite
def deploy_inputs(draw: st.DrawFn) -> tuple[Any, list[BenchEngine], list[EvalEngine]]:
    cfg = config(
        latency_target_ms=draw(st.sampled_from([8.0, 10.0, 15.0, 25.0])),
        max_acc_drop=draw(st.sampled_from([0.2, 0.5, 1.0, 2.0])),
        production_clocks=draw(CLOCKS),
        noise=NoiseConfig(
            latency_margin=draw(st.sampled_from([0.0, 0.05, 0.2])),
            acc_margin=draw(st.sampled_from([0.0, 0.2, 1.0])),
        ),
    )
    paths = [f"engines/e{i}.engine" for i in range(draw(st.integers(0, 7)))]
    bench: list[BenchEngine] = []
    evals: list[EvalEngine] = []
    for p in paths:
        kind = draw(st.sampled_from(["ok", "ok", "ok", "failed", "absent"]))
        if kind == "failed":
            bench.append(bench_failed(p))
        elif kind == "ok":
            locked = draw(st.sampled_from([None, *P99S]))
            default = draw(st.sampled_from([None, *P99S]))
            if locked is None and default is None:  # an ok engine has at least one run
                only = draw(CLOCKS)
                locked, default = (5.0, None) if only == "locked" else (None, 5.0)
            throttled = tuple(
                c for c in ("locked", "default") if draw(st.floats(0, 1)) < 0.2
            )
            bench.append(bench_engine(p, locked, default, throttled))
        kind = draw(st.sampled_from(["ok", "ok", "ok", "failed", "absent"]))
        if kind == "failed":
            evals.append(eval_failed(p))
        elif kind == "ok":
            evals.append(eval_engine(p, draw(st.sampled_from(MAPS))))
    return cfg, bench, evals


def qualifying(
    cfg: Any, bench: list[BenchEngine], evals: list[EvalEngine]
) -> dict[str, tuple[float, float]]:
    """Engines that meet both limits, computed straight from the reports:
    drop <= max_acc_drop and production p99 <= target * (1 - latency_margin)."""
    ev = {e.engine: e for e in evals}
    limit = cfg.latency_target_ms * (1 - cfg.noise.latency_margin)
    out = {}
    for b in bench:
        e = ev.get(b.engine)
        if b.status != "ok" or e is None or e.status != "ok":
            continue
        assert e.map is not None and e.drop is not None
        run = next((r for r in b.runs or [] if r.clocks == cfg.production_clocks), None)
        if run is None or run.throttled:
            continue
        if run.model_only.p99 <= limit + EPS and e.drop <= cfg.max_acc_drop + EPS:
            out[b.engine] = (run.model_only.p99, e.map.map50_95)
    return out


@settings(max_examples=400)
@given(deploy_inputs())
def test_no_passing_engine_is_clearly_more_accurate_than_the_chosen_one(
    inputs: tuple[Any, list[BenchEngine], list[EvalEngine]],
) -> None:
    cfg, bench, evals = inputs
    decision = decide_deploy(cfg, bench_of(*bench), eval_of(*evals))
    passing = qualifying(cfg, bench, evals)
    if not passing:
        assert decision.chosen is None
        return
    assert decision.chosen in passing, "chosen engine does not meet both limits"
    p99, mp = passing[decision.chosen]
    # property 5: no passing engine has mAP clearly higher, beyond acc_margin
    for path, (_, other_map) in passing.items():
        assert not other_map > mp + cfg.noise.acc_margin + EPS, (
            f"{path} is clearly more accurate"
        )
    # and among the equally accurate ones the chosen engine has the lowest p99, then path
    best = max(m for _, m in passing.values())
    for path, (other_p99, other_map) in passing.items():
        if other_map >= best - cfg.noise.acc_margin - EPS:
            assert (other_p99, path) >= (p99, decision.chosen)


@given(deploy_inputs(), st.randoms(use_true_random=False))
def test_deploy_does_not_depend_on_input_order(
    inputs: tuple[Any, list[BenchEngine], list[EvalEngine]], rnd: random.Random
) -> None:
    cfg, bench, evals = inputs
    b2, e2 = list(bench), list(evals)
    rnd.shuffle(b2)
    rnd.shuffle(e2)
    assert decide_deploy(cfg, bench_of(*bench), eval_of(*evals)) == decide_deploy(
        cfg, bench_of(*b2), eval_of(*e2)
    )
