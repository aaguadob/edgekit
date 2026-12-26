"""bench.json and eval.json: the contracts the real `bench` and `eval` commands must write."""

import copy
import json
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from edgekit.report import BenchReport, EvalReport
from edgekit.schemas import SCHEMA_DIR


def stats(p99: float = 12.0) -> dict[str, Any]:
    return {
        "p50": 10.0,
        "p90": 11.0,
        "p99": p99,
        "mean": 10.4,
        "std": 0.8,
        "throughput_fps": 96.0,
    }


def run(
    clocks: str = "locked", p99: float = 12.0, throttled: bool = False
) -> dict[str, Any]:
    return {
        "clocks": clocks,
        "model_only": stats(p99),
        "end_to_end": stats(p99 + 5),
        "throttled": throttled,
        "temperature_c": {"start": 41.0, "end": 55.5},
    }


def ok_engine(path: str = "engines/m_fp16.engine", **kw: Any) -> dict[str, Any]:
    return {
        "engine": path,
        "status": "ok",
        "power_mode": "MAXN",
        "runs": [run()],
        **kw,
    }


def bench(**kw: Any) -> dict[str, Any]:
    return {
        "timestamp": "2027-01-10T14:02:00Z",
        "system": {
            "device": "Jetson Orin Nano",
            "device_family": "orin",
            "supported": True,
            "l4t": "36.4.3",
            "jetpack": "6.2",
            "cuda": "12.6",
            "tensorrt": "10.3",
            "python": "3.10",
        },
        "engines": [ok_engine()],
        "warnings": [],
        "result": "pass",
        **kw,
    }


def eval_ok(
    path: str = "engines/m_fp16.engine", m: float = 40.2, drop: float = 0.4
) -> dict[str, Any]:
    return {
        "engine": path,
        "status": "ok",
        "map": {"map50_95": m, "map50": 60.0},
        "drop": drop,
    }


def eval_report(**kw: Any) -> dict[str, Any]:
    return {
        "timestamp": "2027-01-10T14:05:00Z",
        "val_data_hash": "sha256:aaaa",
        "classes": ["person", "car"],
        "reference": {"map50_95": 40.6, "map50": 61.0},
        "engines": [eval_ok()],
        "warnings": [],
        "result": "pass",
        **kw,
    }


# --- valid -----------------------------------------------------------------------


def test_a_bench_report_round_trips() -> None:
    r = BenchReport.model_validate(bench())
    assert BenchReport.model_validate_json(r.to_json()) == r


def test_a_bench_engine_can_hold_both_clocks_conditions() -> None:
    e = ok_engine(runs=[run("locked", 12), run("default", 15)])
    assert len(BenchReport.model_validate(bench(engines=[e])).engines[0].runs) == 2


def test_a_failed_bench_engine_has_an_error_and_no_measurements() -> None:
    failed = {"engine": "engines/b.engine", "status": "failed", "error": "OOM"}
    r = BenchReport.model_validate(bench(engines=[ok_engine(), failed], result="fail"))
    assert r.engines[1].error == "OOM"
    assert "runs" not in json.loads(r.to_json())["engines"][1]


def test_an_eval_report_round_trips_and_allows_a_negative_drop() -> None:
    better = eval_ok("engines/b.engine", m=41.0, drop=-0.4)
    r = EvalReport.model_validate(eval_report(engines=[eval_ok(), better]))
    assert EvalReport.model_validate_json(r.to_json()) == r


def test_a_failed_eval_engine() -> None:
    failed = {"engine": "engines/b.engine", "status": "failed", "error": "bad output"}
    r = EvalReport.model_validate(
        eval_report(engines=[eval_ok(), failed], result="fail")
    )
    assert r.engines[1].error == "bad output"


# --- must fail -----------------------------------------------------------------------


def bad_bench(mutate: Any) -> dict[str, Any]:
    data = copy.deepcopy(bench())
    mutate(data)
    return data


def test_p99_below_p50_is_rejected() -> None:
    with pytest.raises(ValidationError, match="p99"):
        BenchReport.model_validate(
            bad_bench(
                lambda d: d["engines"][0]["runs"][0]["model_only"].update(p99=5.0)
            )
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("std", -0.1),
        ("mean", -1),
        ("p50", float("nan")),
        ("throughput_fps", float("inf")),
    ],
)
def test_negative_or_non_finite_stats_are_rejected(field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        BenchReport.model_validate(
            bad_bench(
                lambda d: d["engines"][0]["runs"][0]["model_only"].update(
                    {field: value}
                )
            )
        )


def test_an_ok_bench_engine_needs_runs() -> None:
    with pytest.raises(ValidationError, match="runs"):
        BenchReport.model_validate(bad_bench(lambda d: d["engines"][0].update(runs=[])))


def test_an_ok_bench_engine_needs_a_power_mode() -> None:
    with pytest.raises(ValidationError, match="power_mode"):
        BenchReport.model_validate(
            bad_bench(lambda d: d["engines"][0].pop("power_mode"))
        )


def test_two_runs_with_the_same_clocks_are_rejected() -> None:
    with pytest.raises(ValidationError, match="clocks"):
        BenchReport.model_validate(
            bad_bench(lambda d: d["engines"][0].update(runs=[run(), run()]))
        )


def test_an_unknown_clocks_value_is_rejected() -> None:
    with pytest.raises(ValidationError):
        BenchReport.model_validate(
            bad_bench(lambda d: d["engines"][0].update(runs=[run("boost")]))
        )


def test_a_failed_bench_engine_needs_an_error() -> None:
    with pytest.raises(ValidationError, match="error"):
        BenchReport.model_validate(bench(engines=[{"engine": "e", "status": "failed"}]))


def test_a_failed_bench_engine_cannot_carry_runs() -> None:
    failed = {"engine": "e", "status": "failed", "error": "x", "runs": [run()]}
    with pytest.raises(ValidationError, match="runs"):
        BenchReport.model_validate(bench(engines=[failed]))


def test_an_ok_bench_engine_cannot_carry_an_error() -> None:
    with pytest.raises(ValidationError, match="error"):
        BenchReport.model_validate(
            bad_bench(lambda d: d["engines"][0].update(error="x"))
        )


def test_duplicate_engine_paths_are_rejected_in_both_reports() -> None:
    with pytest.raises(ValidationError, match="engines/m_fp16.engine"):
        BenchReport.model_validate(bench(engines=[ok_engine(), ok_engine()]))
    with pytest.raises(ValidationError, match="engines/m_fp16.engine"):
        EvalReport.model_validate(eval_report(engines=[eval_ok(), eval_ok()]))


def test_unknown_bench_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        BenchReport.model_validate(bench(runs=500))


def test_a_drop_that_disagrees_with_the_reference_is_rejected() -> None:
    with pytest.raises(ValidationError, match="drop"):
        EvalReport.model_validate(eval_report(engines=[eval_ok(m=40.2, drop=2.0)]))


def test_a_drop_matches_despite_float_noise() -> None:
    ref, m = 41.2, 39.8
    r = EvalReport.model_validate(
        eval_report(
            reference={"map50_95": ref, "map50": 60.0},
            engines=[eval_ok(m=m, drop=ref - m)],
        )
    )
    assert r.engines[0].drop is not None


@pytest.mark.parametrize("value", [100.5, -1.0, float("nan")])
def test_map_outside_0_to_100_is_rejected(value: float) -> None:
    with pytest.raises(ValidationError):
        EvalReport.model_validate(
            eval_report(reference={"map50_95": value, "map50": 60.0})
        )


def test_a_failed_eval_engine_needs_an_error_and_no_map() -> None:
    with pytest.raises(ValidationError, match="error"):
        EvalReport.model_validate(
            eval_report(engines=[{"engine": "e", "status": "failed"}])
        )
    with pytest.raises(ValidationError, match="map"):
        EvalReport.model_validate(
            eval_report(
                engines=[
                    {
                        "engine": "e",
                        "status": "failed",
                        "error": "x",
                        "map": {"map50_95": 1, "map50": 2},
                    }
                ]
            )
        )


def test_an_ok_eval_engine_needs_map_and_drop() -> None:
    with pytest.raises(ValidationError, match="map"):
        EvalReport.model_validate(
            eval_report(engines=[{"engine": "e", "status": "ok", "drop": 0.0}])
        )


# --- JSON Schemas -----------------------------------------------------------------------


def committed(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / name).read_text())  # type: ignore[no-any-return]


def test_committed_schemas_match_the_models() -> None:
    assert committed("bench.json") == BenchReport.model_json_schema()
    assert committed("eval.json") == EvalReport.model_json_schema()


def test_sample_reports_validate_against_the_committed_schemas() -> None:
    jsonschema.validate(
        json.loads(BenchReport.model_validate(bench()).to_json()),
        committed("bench.json"),
    )
    jsonschema.validate(
        json.loads(EvalReport.model_validate(eval_report()).to_json()),
        committed("eval.json"),
    )


def test_the_schemas_reject_what_they_can_express() -> None:
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**bench(), "result": "maybe"}, committed("bench.json"))
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**eval_report(), "surprise": 1}, committed("eval.json"))
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            bad_bench(lambda d: d["engines"][0]["runs"][0].update(clocks="boost")),
            committed("bench.json"),
        )


# --- system block, validation hash and classes -----------------------------------


def test_a_bench_report_needs_a_system_block() -> None:
    data = bench()
    del data["system"]
    with pytest.raises(ValidationError, match="system"):
        BenchReport.model_validate(data)


def test_a_bench_system_block_uses_the_doctor_fields() -> None:
    data = bench()
    del data["system"]["tensorrt"]
    with pytest.raises(ValidationError, match="tensorrt"):
        BenchReport.model_validate(data)


@pytest.mark.parametrize("field", ["val_data_hash", "classes"])
def test_an_eval_report_needs_val_data_hash_and_classes(field: str) -> None:
    data = eval_report()
    del data[field]
    with pytest.raises(ValidationError, match=field):
        EvalReport.model_validate(data)


@pytest.mark.parametrize(
    "bad",
    [
        {"val_data_hash": ""},
        {"classes": []},
        {"classes": ["a", "a"]},
        {"classes": ["a", ""]},
    ],
)
def test_an_eval_report_rejects_an_empty_hash_and_bad_class_lists(
    bad: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        EvalReport.model_validate(eval_report(**bad))


def test_the_schemas_require_the_new_fields() -> None:
    data = bench()
    del data["system"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data, committed("bench.json"))
    data2 = eval_report()
    del data2["classes"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data2, committed("eval.json"))
