import json
import re

import pytest
from pydantic import ValidationError

from edgekit.report import (
    CheckResult,
    DoctorReport,
    ReportWarning,
    SystemInfo,
    utc_now_iso,
)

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


def make(checks: list[CheckResult], result: str = "pass") -> DoctorReport:
    return DoctorReport(
        timestamp="2027-01-10T14:02:00Z",
        target="host",
        system=SYSTEM,
        checks=checks,
        result=result,
    )


def test_fix_is_omitted_when_empty_and_kept_when_set() -> None:
    report = make(
        [
            CheckResult(id="numpy_compat", status="pass", detail="numpy 1.26"),
            CheckResult(
                id="opencv_cuda",
                status="fail",
                detail="no cuda",
                fix="use a CUDA build",
            ),
        ],
        result="fail",
    )
    data = json.loads(report.to_json())
    assert "fix" not in data["checks"][0]
    assert data["checks"][1]["fix"] == "use a CUDA build"


def test_report_has_exactly_the_spec_keys() -> None:
    data = json.loads(make([]).to_json())
    assert list(data) == [
        "timestamp",
        "target",
        "system",
        "checks",
        "warnings",
        "result",
    ]
    assert list(data["system"]) == [
        "device", "device_family", "supported", "l4t", "jetpack", "cuda", "tensorrt", "python",
    ]  # fmt: skip


def test_json_round_trips() -> None:
    report = make([CheckResult(id="torch_cuda", status="pass", detail="torch 2.7")])
    assert DoctorReport.model_validate_json(report.to_json()) == report


def test_timestamp_has_no_microseconds_and_ends_with_z() -> None:
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", utc_now_iso())


def test_unknown_status_is_rejected() -> None:
    with pytest.raises(ValidationError):
        CheckResult(id="x", status="maybe", detail="")  # type: ignore[arg-type]


def test_warnings_is_always_present_and_empty_when_there_are_none() -> None:
    assert json.loads(make([]).to_json())["warnings"] == []


def test_warning_has_exactly_id_and_message() -> None:
    report = make([]).model_copy(
        update={"warnings": [ReportWarning(id="w", message="m")]}
    )
    assert json.loads(report.to_json())["warnings"] == [{"id": "w", "message": "m"}]
    assert DoctorReport.model_validate_json(report.to_json()) == report


def test_warning_without_a_message_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ReportWarning(id="w")  # type: ignore[call-arg]
