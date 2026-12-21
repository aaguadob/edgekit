"""doctor on a real Jetson. Run with: uv run pytest -m jetson tests/hardware

Written before the device arrived; none of this has run on hardware yet.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from edgekit.cli import app
from edgekit.report import DoctorReport

runner = CliRunner()

NEEDS_CONTAINER_TARGET = (
    "needs `doctor --target container:<image>` (comes with the env task)"
)


@pytest.mark.jetson
def test_host_doctor_passes_on_a_real_jetson(tmp_path: Path) -> None:
    # Needs Docker with the nvidia runtime and the L4T test image pulled beforehand
    # (doctor never pulls; if it is missing the fix says which `docker pull` to run).
    out = tmp_path / "doctor.json"
    result = runner.invoke(app, ["doctor", "--report", str(out)])
    report = DoctorReport.model_validate_json(out.read_text())
    assert result.exit_code == 0, result.output
    assert report.system.supported and report.result == "pass"


@pytest.mark.jetson
@pytest.mark.skip(reason=NEEDS_CONTAINER_TARGET)
def test_known_good_container_passes(tmp_path: Path) -> None:
    out = tmp_path / "doctor.json"
    result = runner.invoke(
        app,
        ["doctor", "--target", "container:<known-good-image>", "--report", str(out)],
    )
    assert result.exit_code == 0, result.output


@pytest.mark.jetson
@pytest.mark.skip(reason=NEEDS_CONTAINER_TARGET)
def test_broken_container_fails_exactly_numpy_and_opencv(tmp_path: Path) -> None:
    # A deliberately broken image: NumPy 2 and OpenCV without CUDA.
    out = tmp_path / "doctor.json"
    result = runner.invoke(
        app, ["doctor", "--target", "container:<broken-image>", "--report", str(out)]
    )
    report = DoctorReport.model_validate_json(out.read_text())
    assert result.exit_code == 1
    assert {c.id for c in report.checks if c.status == "fail"} == {
        "numpy_compat",
        "opencv_cuda",
    }
