"""decide_clean: the pure rule from SPEC.md, section "clean"."""

from typing import Any

import pytest

from edgekit.decisions.clean import (
    CleanRun,
    CleanVerdict,
    EngineRecord,
    decide_clean,
    group_key,
)
from edgekit.deploy_config import CleanConfig, NoiseConfig

CLEAN = CleanConfig()  # fixed [imgsz]
NOISE = NoiseConfig()  # latency_margin 0.05, acc_margin 0.2


def rec(
    path: str,
    locked: float | None = 10.0,
    mAP: float | None = 40.0,
    default: float | None = None,
    throttled: tuple[str, ...] = (),
    chosen: bool = False,
    **over: Any,
) -> EngineRecord:
    runs = tuple(
        CleanRun(clocks=c, p99_ms=p, throttled=c in throttled)  # type: ignore[arg-type]
        for c, p in (("locked", locked), ("default", default))
        if p is not None
    )
    base: dict[str, Any] = {
        "engine": path,
        "device": "Jetson Orin Nano",
        "tensorrt": "10.3",
        "val_hash": "abc",
        "classes": ("person", "car"),
        "power_mode": "MAXN",
        "fixed": {"imgsz": 640},
        "runs": runs,
        "map50_95": mAP,
        "chosen": chosen,
    }
    return EngineRecord(**{**base, **over})


def verdicts(*records: EngineRecord, clocks: str = "locked") -> dict[str, CleanVerdict]:
    out = decide_clean(list(records), CLEAN, NOISE, clocks)  # type: ignore[arg-type]
    return {v.engine: v for v in out}


# --- the rule ------------------------------------------------------------------------


def test_an_int8_engine_beaten_by_fp16_on_both_is_deleted_with_the_reason() -> None:
    v = verdicts(
        rec("int8", locked=11.9, mAP=39.8),
        rec("fp16", locked=11.2, mAP=41.2),
    )
    assert v["int8"].action == "delete" and v["fp16"].action == "keep"
    assert (
        v["int8"].reason
        == "dominated by fp16 (p99 11.2 ms vs 11.9 ms, mAP 41.2 vs 39.8)"
    )
    assert v["int8"].dominated_by == "fp16"


def test_a_faster_but_less_accurate_pair_keeps_both() -> None:
    v = verdicts(rec("int8", locked=6, mAP=38), rec("fp16", locked=12, mAP=41))
    assert {e.action for e in v.values()} == {"keep"}


def test_a_difference_inside_both_margins_keeps_both() -> None:
    # latency 10.0 vs 10.4 is 4% (< 5%); mAP differs by 0.1 (< 0.2)
    v = verdicts(rec("a", locked=10.4, mAP=40.0), rec("b", locked=10.0, mAP=40.1))
    assert {e.action for e in v.values()} == {"keep"}


def test_latency_margin_is_relative_to_the_slower_engine() -> None:
    # B is 5.5% faster than A (> 5%): A is deleted
    assert (
        verdicts(rec("a", locked=10.0), rec("b", locked=9.45))["a"].action == "delete"
    )
    # exactly at the margin is not "clearly better"
    assert verdicts(rec("a", locked=10.0), rec("b", locked=9.5))["a"].action == "keep"


def test_better_by_accuracy_margin_alone_deletes() -> None:
    v = verdicts(rec("a", locked=10, mAP=40.0), rec("b", locked=10, mAP=40.3))
    assert v["a"].action == "delete"


def test_a_decimal_difference_exactly_at_the_margin_is_not_clearly_better() -> None:
    # 40.2 - 40.0 is 0.20000000000000284 in floats, but it is exactly acc_margin 0.2
    v = verdicts(rec("a", locked=10, mAP=40.0), rec("b", locked=10, mAP=40.2))
    assert {e.action for e in v.values()} == {"keep"}
    # and 10.0 vs 9.5 is exactly the 5% latency margin
    v = verdicts(rec("a", locked=10.0), rec("b", locked=9.5))
    assert {e.action for e in v.values()} == {"keep"}


def test_exact_equality_keeps_both() -> None:
    v = verdicts(rec("a"), rec("b"))
    assert {e.action for e in v.values()} == {"keep"}


def test_a_chain_names_the_undominated_engine() -> None:
    v = verdicts(
        rec("a", locked=20, mAP=38),
        rec("b", locked=14, mAP=39),
        rec("c", locked=9, mAP=40),
    )
    assert v["c"].action == "keep"
    assert v["a"].action == "delete" and v["a"].dominated_by == "c"
    assert v["b"].action == "delete" and v["b"].dominated_by == "c"


# --- groups: never compared across different conditions ------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("tensorrt", "10.4"),
        ("device", "Jetson Orin NX"),
        ("val_hash", "zzz"),
        ("classes", ("person",)),
        ("power_mode", "15W"),
        ("fixed", {"imgsz": 320}),
    ],
)
def test_engines_in_different_groups_are_never_compared(field: str, value: Any) -> None:
    v = verdicts(
        rec("a", locked=20, mAP=38), rec("b", locked=9, mAP=40, **{field: value})
    )
    assert {e.action for e in v.values()} == {"keep"}


def test_the_group_key_is_stable_for_equal_conditions_and_differs_otherwise() -> None:
    assert group_key(rec("a")) == group_key(rec("b"))
    assert group_key(rec("a")) != group_key(rec("a", tensorrt="10.4"))


def test_fixed_model_groups_by_model_and_imgsz_together() -> None:
    clean = CleanConfig(fixed=["model", "imgsz"])
    fx = {"model": "m1", "imgsz": 640}
    a = rec("a", locked=20, mAP=38, fixed=fx)
    b = rec("b", locked=9, mAP=40, fixed=fx)
    c = rec("c", locked=9, mAP=40, fixed={"model": "m2", "imgsz": 640})
    out = {v.engine: v for v in decide_clean([a, b, c], clean, NOISE, "locked")}
    assert out["a"].action == "delete" and out["a"].dominated_by == "b"
    assert out["b"].action == "keep" and out["c"].action == "keep"


def test_fixed_keys_must_match_the_config() -> None:
    with pytest.raises(ValueError, match="fixed"):
        decide_clean([rec("a", fixed={})], CLEAN, NOISE, "locked")
    with pytest.raises(ValueError, match="fixed"):
        decide_clean(
            [rec("a", fixed={"imgsz": 640, "extra": 1})], CLEAN, NOISE, "locked"
        )


def test_duplicate_engine_paths_are_rejected() -> None:
    with pytest.raises(ValueError, match="more than once"):
        decide_clean([rec("a"), rec("a")], CLEAN, NOISE, "locked")


# --- never deleted ---------------------------------------------------------------------


def test_the_chosen_engine_is_kept_even_when_dominated() -> None:
    v = verdicts(rec("a", locked=20, mAP=38, chosen=True), rec("b", locked=9, mAP=40))
    assert v["a"].action == "keep" and "chosen" in v["a"].reason
    assert v["b"].action == "keep"


def test_an_engine_without_an_eval_report_is_kept() -> None:
    v = verdicts(rec("a", locked=20, mAP=None), rec("b", locked=9, mAP=40))
    assert (
        v["a"].action == "keep"
        and "missing measurement" in v["a"].reason
        and "eval" in v["a"].reason
    )


def test_an_engine_without_a_bench_report_is_kept() -> None:
    v = verdicts(rec("a", locked=None, mAP=38), rec("b", locked=9, mAP=40))
    assert v["a"].action == "keep" and "bench" in v["a"].reason


def test_a_missing_engine_does_not_dominate_anyone() -> None:
    v = verdicts(rec("a", locked=20, mAP=38), rec("b", locked=9, mAP=None))
    assert v["a"].action == "keep"


def test_a_throttled_engine_is_kept_even_if_dominated() -> None:
    v = verdicts(
        rec("a", locked=20, mAP=38, throttled=("locked",)), rec("b", locked=9, mAP=40)
    )
    assert v["a"].action == "keep"
    assert v["a"].reason == "measurement invalid: thermal throttling"


def test_a_throttled_would_be_dominator_causes_no_deletion() -> None:
    v = verdicts(
        rec("a", locked=20, mAP=38), rec("b", locked=9, mAP=40, throttled=("locked",))
    )
    assert v["a"].action == "keep"


# --- production clocks -------------------------------------------------------------------


def test_only_production_clocks_runs_are_compared() -> None:
    # A is dominated at default clocks but not at locked clocks
    a = rec("a", locked=10, default=20, mAP=40)
    b = rec("b", locked=11, default=9, mAP=40.3)
    assert {e.action for e in verdicts(a, b, clocks="locked").values()} == {"keep"}
    assert verdicts(a, b, clocks="default")["a"].action == "delete"


def test_an_engine_with_no_production_run_is_kept_as_a_missing_measurement() -> None:
    v = verdicts(rec("a", locked=None, default=20, mAP=38), rec("b", locked=9, mAP=40))
    assert v["a"].action == "keep" and "no locked-clocks bench run" in v["a"].reason


def test_a_throttled_default_run_does_not_matter_for_locked_production() -> None:
    v = verdicts(
        rec("a", locked=20, default=21, mAP=38, throttled=("default",)),
        rec("b", locked=9, mAP=40),
    )
    assert v["a"].action == "delete"


def test_duplicate_run_clocks_in_a_record_are_rejected() -> None:
    runs = (CleanRun("locked", 1.0, False), CleanRun("locked", 2.0, False))
    with pytest.raises(ValueError, match="clocks"):
        decide_clean([rec("a", runs=runs)], CLEAN, NOISE, "locked")


# --- output ------------------------------------------------------------------------------


def test_verdicts_are_sorted_by_engine_path_and_cover_every_record() -> None:
    out = decide_clean([rec("z"), rec("a"), rec("m")], CLEAN, NOISE, "locked")
    assert [v.engine for v in out] == ["a", "m", "z"]


def test_no_records_gives_no_verdicts() -> None:
    assert decide_clean([], CLEAN, NOISE, "locked") == []
