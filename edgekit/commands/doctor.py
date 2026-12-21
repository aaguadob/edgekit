"""edgekit doctor: check whether a Jetson environment can run the pipeline.

Read-only: it never installs or changes anything. See SPEC.md, section "doctor".
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer

from edgekit.checks import HOST_CHECKS, Check
from edgekit.device import MODEL_PATH, SUPPORTED_DEVICES, UNKNOWN, detect
from edgekit.exit_codes import ExitCode
from edgekit.probes import Probes, real_probes
from edgekit.report import (
    CheckResult,
    DoctorReport,
    ReportWarning,
    SystemInfo,
    utc_now_iso,
)

DEFAULT_REPORT = Path("reports/doctor.json")


def get_probes() -> Probes:
    """The probes doctor uses; tests replace this to run on a machine without a Jetson."""
    return real_probes()


def run_checks(checks: Sequence[Check], probes: Probes) -> list[CheckResult]:
    """Run every check. One failing or crashing check never stops the others."""
    results: list[CheckResult] = []
    for c in checks:
        try:
            results.append(c.check(probes))
        except Exception as exc:  # noqa: BLE001  a crash is reported as a failure
            results.append(
                CheckResult(
                    id=c.ID,
                    status="fail",
                    detail=f"check crashed: {type(exc).__name__}: {exc}",
                    fix="this is a bug in edgekit doctor; please report it",
                )
            )
    return results


def _write(report: DoctorReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.to_json() + "\n", encoding="utf-8")


def _warnings(system: SystemInfo) -> list[ReportWarning]:
    """Things worth knowing that do not make the environment fail."""
    if system.supported and system.jetpack == UNKNOWN:
        return [
            ReportWarning(
                id="jetpack_unmapped",
                message=(
                    f"L4T {system.l4t} is not in edgekit's JetPack table, so JetPack is "
                    "reported as unknown. The device is still supported (Orin, L4T 36)."
                ),
            )
        ]
    return []


def _report(target: str, system: SystemInfo, checks: list[CheckResult]) -> DoctorReport:
    failed = not system.supported or any(c.status == "fail" for c in checks)
    return DoctorReport(
        timestamp=utc_now_iso(),
        target=target,
        system=system,
        checks=checks,
        warnings=_warnings(system),
        result="fail" if failed else "pass",
    )


def _summary(report: DoctorReport, path: Path) -> None:
    s = report.system
    typer.echo(f"edgekit doctor: {s.device}, L4T {s.l4t} (JetPack {s.jetpack})")
    for c in report.checks:
        typer.echo(f"  [{'pass' if c.status == 'pass' else 'FAIL'}] {c.id}: {c.detail}")
        if c.fix:
            typer.echo(f"         fix: {c.fix}")
    for w in report.warnings:
        typer.echo(f"warning: {w.message}", err=True)
    typer.echo(f"result: {report.result}  (report: {path})")


def run(
    target: Annotated[
        str, typer.Option(help="host (container:<image> comes with `edgekit env`).")
    ] = "host",
    report: Annotated[
        Path, typer.Option(help="Where to write the JSON report.")
    ] = DEFAULT_REPORT,
) -> None:
    """Detect the device and versions, and test that each component actually works; never changes anything."""
    if target != "host":
        if target.startswith("container:"):
            why = "--target container:<image> is not available yet; it comes with `edgekit env`."
        else:
            why = f"unknown target {target!r}; use 'host'."
        typer.echo(f"doctor: {why}", err=True)
        raise typer.Exit(ExitCode.CANNOT_RUN)

    probes = get_probes()
    system = detect(probes)

    if not system.supported:
        _write(_report(target, system, []), report)
        supported = ", ".join(SUPPORTED_DEVICES)
        if system.device == UNKNOWN:
            typer.echo(
                f"doctor: not a Jetson ({MODEL_PATH} not found). "
                f"edgekit supports: {supported} on JetPack 6.x.",
                err=True,
            )
        else:
            typer.echo(
                f"doctor: unsupported device {system.device} (L4T {system.l4t}). "
                f"Supported devices: {supported}, on JetPack 6.x (L4T 36).",
                err=True,
            )
        raise typer.Exit(ExitCode.CANNOT_RUN)

    result = _report(target, system, run_checks(HOST_CHECKS, probes))
    _write(result, report)
    _summary(result, report)
    raise typer.Exit(ExitCode.SUCCESS if result.result == "pass" else ExitCode.FAILED)
