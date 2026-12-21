"""decide_deploy: the pure rule from SPEC.md, section "deploy"."""

from measure_fixtures import (
    bench_engine,
    bench_failed,
    bench_of,
    config,
    eval_engine,
    eval_failed,
    eval_of,
)

from edgekit.decisions.deploy import decide_deploy
from edgekit.deploy_config import CleanConfig

# defaults from the template: latency_target_ms 20, max_acc_drop 1.0, production "locked",
# clean.latency_margin 0.05 (so an engine needs p99 <= 19 ms), clean.acc_margin 0.2


def test_all_engines_fail_so_deploy_refuses_and_explains_each() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=25), bench_engine("b", locked=30)),
        eval_of(eval_engine("a", 40), eval_engine("b", 38)),
    )
    assert d.chosen is None
    assert [v.status for v in d.engines] == ["fail", "fail"]
    assert all(v.reasons for v in d.engines)


def test_exactly_one_engine_passes_and_is_chosen() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=25), bench_engine("b", locked=12)),
        eval_of(eval_engine("a", 40), eval_engine("b", 39.5)),
    )
    assert d.chosen == "b"
    assert {v.engine: v.status for v in d.engines} == {"a": "fail", "b": "chosen"}


def test_of_two_passing_engines_the_more_accurate_one_wins_even_if_slower() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("fast", locked=9), bench_engine("accurate", locked=18)),
        eval_of(eval_engine("fast", 39.5), eval_engine("accurate", 40.0)),
    )
    assert d.chosen == "accurate"
    assert {v.engine: v.status for v in d.engines} == {
        "fast": "pass",
        "accurate": "chosen",
    }


def test_with_map_within_acc_margin_the_faster_engine_wins() -> None:
    # 39.9 is within acc_margin (0.2) of the best (40.0), so speed decides
    d = decide_deploy(
        config(),
        bench_of(bench_engine("fast", locked=9), bench_engine("accurate", locked=18)),
        eval_of(eval_engine("fast", 39.9), eval_engine("accurate", 40.0)),
    )
    assert d.chosen == "fast"


def test_acc_margin_boundary_is_inclusive_and_candidates_are_measured_from_the_best() -> (
    None
):
    cfg = config(clean=CleanConfig(acc_margin=0.5))
    bench = bench_of(
        bench_engine("a", locked=9),
        bench_engine("b", locked=10),
        bench_engine("c", locked=18),
    )
    # best 41.0; a is exactly 0.5 below (a candidate), b is 0.6 below (not)
    ev = eval_of(eval_engine("a", 40.5), eval_engine("b", 40.4), eval_engine("c", 41.0))
    assert decide_deploy(cfg, bench, ev).chosen == "a"


def test_a_p99_of_19_8_ms_fails_a_20_ms_target_with_a_5_percent_margin() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=19.8)),
        eval_of(eval_engine("a", 40)),
    )
    (v,) = d.engines
    assert d.chosen is None and v.status == "fail"
    assert (
        len(v.reasons) == 1 and "19.8" in v.reasons[0] and "limit 19 ms" in v.reasons[0]
    )


def test_decimal_values_exactly_at_a_margin_count_as_exactly_at_it() -> None:
    # 40.0 - 39.8 is 0.20000000000000284 in floats, but it is exactly the 0.2 margin
    d = decide_deploy(
        config(),
        bench_of(bench_engine("fast", locked=9), bench_engine("slow", locked=18)),
        eval_of(eval_engine("fast", 39.8), eval_engine("slow", 40.0)),
    )
    assert d.chosen == "fast"
    # a p99 of exactly 19 ms is the limit for a 20 ms target with a 5% margin
    at_limit = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=19.0)),
        eval_of(eval_engine("a", 40)),
    )
    assert at_limit.chosen == "a"
    # and a drop of exactly 1.0 point (41.2 - 40.2) is at max_acc_drop, not above it
    drop = decide_deploy(
        config(max_acc_drop=1.0),
        bench_of(bench_engine("a", locked=10)),
        eval_of(eval_engine("a", 39.0)),
    )
    assert drop.chosen == "a"


def test_the_latency_limit_is_target_times_one_minus_latency_margin() -> None:
    cfg = config(
        latency_target_ms=20, clean=CleanConfig(latency_margin=0.25)
    )  # limit 15
    ev = eval_of(eval_engine("a", 40), eval_engine("b", 40))
    ok = decide_deploy(
        cfg,
        bench_of(bench_engine("a", locked=15.0), bench_engine("b", locked=15.1)),
        ev,
    )
    assert ok.chosen == "a"  # exactly at the limit passes
    assert next(v for v in ok.engines if v.engine == "b").status == "fail"
    zero = decide_deploy(
        config(clean=CleanConfig(latency_margin=0)),
        bench_of(bench_engine("a", locked=20.0)),
        eval_of(eval_engine("a", 40)),
    )
    assert zero.chosen == "a"  # no margin: the old rule


def test_equal_p99_with_a_clearly_different_map_goes_to_the_more_accurate() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=10), bench_engine("b", locked=10)),
        eval_of(eval_engine("a", 39.5), eval_engine("b", 40.0)),
    )
    assert d.chosen == "b"


def test_a_full_tie_goes_to_the_engine_path_in_alphabetical_order() -> None:
    d = decide_deploy(
        config(),
        bench_of(
            bench_engine("engines/z.engine", locked=10),
            bench_engine("engines/a.engine", locked=10),
        ),
        eval_of(
            eval_engine("engines/z.engine", 40), eval_engine("engines/a.engine", 40)
        ),
    )
    assert d.chosen == "engines/a.engine"


def test_accuracy_passes_but_latency_fails() -> None:
    d = decide_deploy(
        config(), bench_of(bench_engine("a", locked=25)), eval_of(eval_engine("a", 40))
    )
    (v,) = d.engines
    assert d.chosen is None and v.status == "fail"
    assert len(v.reasons) == 1 and "latency" in v.reasons[0] and "25" in v.reasons[0]


def test_latency_passes_but_accuracy_fails() -> None:
    d = decide_deploy(
        config(), bench_of(bench_engine("a", locked=10)), eval_of(eval_engine("a", 38))
    )
    (v,) = d.engines
    assert d.chosen is None and len(v.reasons) == 1 and "accuracy" in v.reasons[0]


def test_both_limits_failing_gives_two_reasons() -> None:
    d = decide_deploy(
        config(), bench_of(bench_engine("a", locked=25)), eval_of(eval_engine("a", 38))
    )
    assert len(d.engines[0].reasons) == 2


def test_an_accuracy_drop_exactly_at_max_acc_drop_passes() -> None:
    d = decide_deploy(
        config(max_acc_drop=1.0),
        bench_of(bench_engine("a", locked=10)),
        eval_of(eval_engine("a", 39.0)),
    )
    assert d.chosen == "a"


def test_an_engine_missing_from_eval_is_a_missing_measurement() -> None:
    d = decide_deploy(config(), bench_of(bench_engine("a", locked=10)), eval_of())
    (v,) = d.engines
    assert (
        d.chosen is None
        and "missing measurement" in v.reasons[0]
        and "eval" in v.reasons[0]
    )


def test_an_engine_missing_from_bench_is_a_missing_measurement() -> None:
    d = decide_deploy(config(), bench_of(), eval_of(eval_engine("a", 40)))
    assert d.chosen is None and "bench" in d.engines[0].reasons[0]


def test_a_failed_bench_engine_carries_its_error() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_failed("a", "CUDA out of memory")),
        eval_of(eval_engine("a", 40)),
    )
    assert d.chosen is None and any(
        "CUDA out of memory" in r for r in d.engines[0].reasons
    )


def test_a_failed_eval_engine_carries_its_error() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("a", locked=10)),
        eval_of(eval_failed("a", "NaN boxes")),
    )
    assert any("NaN boxes" in r for r in d.engines[0].reasons)


def test_a_throttled_engine_fails_even_if_it_would_be_fastest() -> None:
    d = decide_deploy(
        config(),
        bench_of(
            bench_engine("fast", locked=5, throttled=("locked",)),
            bench_engine("slow", locked=15),
        ),
        eval_of(eval_engine("fast", 40), eval_engine("slow", 40)),
    )
    assert d.chosen == "slow"
    fast = next(v for v in d.engines if v.engine == "fast")
    assert fast.status == "fail"
    assert fast.reasons == ["measurement invalid: thermal throttling"]


def test_a_target_that_passes_locked_but_fails_at_default_clocks() -> None:
    bench = bench_of(bench_engine("a", locked=15, default=25))
    ev = eval_of(eval_engine("a", 40))
    assert decide_deploy(config(production_clocks="locked"), bench, ev).chosen == "a"
    refused = decide_deploy(config(production_clocks="default"), bench, ev)
    assert refused.chosen is None and "25" in refused.engines[0].reasons[0]


def test_a_missing_production_clocks_run_is_a_missing_measurement() -> None:
    bench = bench_of(bench_engine("a", default=10))
    d = decide_deploy(
        config(production_clocks="locked"), bench, eval_of(eval_engine("a", 40))
    )
    assert d.chosen is None
    assert d.engines[0].reasons == ["missing measurement: no locked-clocks bench run"]


def test_only_the_production_run_throttling_matters() -> None:
    bench = bench_of(bench_engine("a", locked=10, default=12, throttled=("default",)))
    d = decide_deploy(
        config(production_clocks="locked"), bench, eval_of(eval_engine("a", 40))
    )
    assert d.chosen == "a"


def test_no_engines_at_all_refuses() -> None:
    d = decide_deploy(config(), bench_of(), eval_of())
    assert d.chosen is None and d.engines == []


def test_engines_are_listed_sorted_by_path() -> None:
    d = decide_deploy(
        config(),
        bench_of(bench_engine("b", locked=10), bench_engine("a", locked=10)),
        eval_of(eval_engine("b", 40), eval_engine("a", 40)),
    )
    assert [v.engine for v in d.engines] == ["a", "b"]
