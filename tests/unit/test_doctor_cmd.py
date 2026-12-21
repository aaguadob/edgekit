import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import fixtures as fx
import pytest
from typer.testing import CliRunner

from edgekit.checks import CONTAINER_CHECKS
from edgekit.cli import app
from edgekit.commands import doctor as doctor_cmd
from edgekit.probes import Probes
from edgekit.report import CheckResult, DoctorReport

runner = CliRunner()


def invoke(
    monkeypatch: pytest.MonkeyPatch, probes: Probes, *args: str
) -> "tuple[int, str]":
    monkeypatch.setattr(doctor_cmd, "get_probes", lambda: probes)
    result = runner.invoke(app, ["doctor", *args])
    return result.exit_code, result.output


def read(path: Path) -> DoctorReport:
    return DoctorReport.model_validate_json(path.read_text())


def test_healthy_host_exits_0_and_writes_a_passing_report(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "doctor.json"
    code, text = invoke(monkeypatch, fx.jp62_orin_nano(), "--report", str(out))
    assert code == 0
    report = read(out)
    assert report.result == "pass" and report.target == "host"
    assert report.warnings == []
    assert [c.id for c in report.checks] == ["docker_runtime"]
    assert report.system.jetpack == "6.2" and report.system.supported
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", report.timestamp)
    assert "docker_runtime" in text and "pass" in text


def test_failing_check_exits_1_and_prints_the_fix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "doctor.json"
    code, text = invoke(
        monkeypatch, fx.docker_no_nvidia_runtime(), "--report", str(out)
    )
    assert code == 1
    report = read(out)
    assert report.result == "fail" and report.checks[0].fix
    assert report.warnings == []
    assert report.checks[0].fix in text


def test_unsupported_device_exits_2_with_the_supported_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "doctor.json"
    code, text = invoke(monkeypatch, fx.unsupported_device(), "--report", str(out))
    assert code == 2
    for name in ("Jetson Orin Nano", "Jetson Orin NX", "Jetson AGX Orin"):
        assert name in text
    report = read(out)
    assert report.system.supported is False and report.checks == []
    assert report.warnings == []
    assert report.result == "fail"


def test_not_a_jetson_exits_2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out = tmp_path / "doctor.json"
    probes = fx.with_files(fx.healthy(), model=None, tegra=None)
    code, text = invoke(monkeypatch, probes, "--report", str(out))
    assert code == 2 and "not a jetson" in text.lower()
    assert read(out).system.device == "unknown" and read(out).warnings == []


def test_report_path_is_created_and_default_is_reports_doctor_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    nested = tmp_path / "a" / "b" / "d.json"
    invoke(monkeypatch, fx.healthy(), "--report", str(nested))
    assert nested.exists()
    monkeypatch.chdir(tmp_path)
    invoke(monkeypatch, fx.healthy())
    assert (tmp_path / "reports" / "doctor.json").exists()


@pytest.mark.parametrize("target", ["container:jetson-yolo:0.1", "bogus"])
def test_unsupported_targets_exit_2_and_write_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: str
) -> None:
    out = tmp_path / "doctor.json"
    code, text = invoke(
        monkeypatch, fx.healthy(), "--target", target, "--report", str(out)
    )
    assert code == 2 and not out.exists()
    assert ("env" in text) if target.startswith("container") else ("bogus" in text)


# --- every check runs, whatever fails ----------------------------------------


def test_one_failing_check_does_not_stop_the_others() -> None:
    probes = fx.healthy(
        numpy_info=fx.numpy2().numpy_info, cv2_info=fx.opencv_no_cuda().cv2_info
    )
    results = doctor_cmd.run_checks(CONTAINER_CHECKS, probes)
    assert [r.id for r in results] == [
        "torch_cuda", "opencv_cuda", "numpy_compat", "trt_engine",
    ]  # fmt: skip
    failed = {r.id for r in results if r.status == "fail"}
    assert failed == {"opencv_cuda", "numpy_compat"}


def test_a_check_that_raises_becomes_a_failure_and_the_rest_still_run() -> None:
    def boom(_: Probes) -> CheckResult:
        raise RuntimeError("kaboom")

    checks = [
        SimpleNamespace(ID="first", check=boom),
        SimpleNamespace(
            ID="second",
            check=lambda _: CheckResult(id="second", status="pass", detail="ok"),
        ),
    ]
    results = doctor_cmd.run_checks(checks, fx.healthy())  # type: ignore[arg-type]
    assert [(r.id, r.status) for r in results] == [
        ("first", "fail"),
        ("second", "pass"),
    ]
    assert "kaboom" in results[0].detail and results[0].fix


def test_report_lists_all_failures_from_the_cli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "doctor.json"
    monkeypatch.setattr(doctor_cmd, "HOST_CHECKS", CONTAINER_CHECKS)
    probes = fx.healthy(
        numpy_info=fx.numpy2().numpy_info, cv2_info=fx.opencv_no_cuda().cv2_info
    )
    code, _ = invoke(monkeypatch, probes, "--report", str(out))
    assert code == 1
    data = json.loads(out.read_text())
    assert [c["id"] for c in data["checks"] if c["status"] == "fail"] == [
        "opencv_cuda", "numpy_compat",
    ]  # fmt: skip
    assert len(data["checks"]) == 4
    assert data["warnings"] == []


@pytest.mark.skipif(
    os.path.exists("/proc/device-tree/model"), reason="this is a Jetson"
)
def test_real_probes_on_a_non_jetson_exit_2_not_a_jetson(tmp_path: Path) -> None:
    result = runner.invoke(app, ["doctor", "--report", str(tmp_path / "d.json")])
    assert result.exit_code == 2 and "not a jetson" in result.output.lower()


# --- an Orin whose L4T version is not in the JetPack table ---------------------


def test_unmapped_l4t_warns_but_stays_supported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "doctor.json"
    probes = fx.with_files(fx.healthy(), tegra=fx.TEGRA_UNMAPPED)
    code, text = invoke(monkeypatch, probes, "--report", str(out))
    assert code == 0  # a warning is not a failure
    data = json.loads(out.read_text())
    assert data["system"]["jetpack"] == "unknown" and data["system"]["l4t"] == "36.9.9"
    assert data["system"]["supported"] is True and data["result"] == "pass"
    assert "warning" in text.lower() and "36.9.9" in text and "jetpack" in text.lower()
    # the same warning is in the report, as {"id", "message"}
    assert [w["id"] for w in data["warnings"]] == ["jetpack_unmapped"]
    assert set(data["warnings"][0]) == {"id", "message"}
    assert "36.9.9" in data["warnings"][0]["message"]
    assert data["warnings"][0]["message"] in text.replace("\n", " ")
    assert list(data) == [
        "timestamp",
        "target",
        "system",
        "checks",
        "warnings",
        "result",
    ]


def test_known_l4t_prints_no_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "d.json"
    code, text = invoke(monkeypatch, fx.healthy(), "--report", str(out))
    assert code == 0 and "warning" not in text.lower()
    assert json.loads(out.read_text())["warnings"] == []
