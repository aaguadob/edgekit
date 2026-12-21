"""edgekit init: create the folder for one model deployment. See SPEC.md, section "init".

Runs on the base system: no network, no LibreYOLO import, no model download.
"""

from __future__ import annotations

import shutil
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer

from edgekit.deploy_config import (
    ConfigError,
    new_deploy_config,
    parse_deploy_yaml,
    render_deploy_yaml,
)
from edgekit.exit_codes import ExitCode
from edgekit.report import InitModel, InitReport, ReportWarning, utc_now_iso

UNKNOWN_LICENSE = "UNKNOWN"

# folder -> one line saying what goes there (wording from SPEC.md's layout comments)
FOLDERS = {
    "models": "Source model (.pt) for this deployment.",
    "data/val": "Validation images and labels (YOLO format).",
    "data/calib": "Calibration images for INT8.",
    "engines": "Built ONNX files and TensorRT engines.",
    "reports": "JSON reports from every command.",
}


class ModelSource(str, Enum):
    FILE = "file"
    NAME = "name"


def _stop(message: str, code: ExitCode) -> typer.Exit:
    typer.echo(f"init: {message}", err=True)
    return typer.Exit(code)


def _is_path(model: str) -> bool:
    """A local checkpoint if the file exists or the text contains a path separator.
    Anything else is a LibreYOLO model name (such names may end in .pt and are
    downloaded by name later, inside the container)."""
    return Path(model).is_file() or "/" in model


def run(
    name: Annotated[str, typer.Argument(help="Project folder to create.")],
    model: Annotated[
        str, typer.Option(help="Path to a checkpoint, or a LibreYOLO model name.")
    ],
    model_source: Annotated[
        ModelSource | None,
        typer.Option(
            "--model-source",
            help="Treat --model as a checkpoint file or a LibreYOLO model name "
            "(default: a file if it exists or contains a /, otherwise a name).",
        ),
    ] = None,
    license_id: Annotated[
        str | None,
        typer.Option(
            "--license", help="License id of the model weights (for example MIT)."
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="Rewrite the files init writes in an existing folder."
        ),
    ] = False,
) -> None:
    """Create the folder and deploy.yaml for one model deployment."""
    # 1. Validate every input before touching the disk, so exit 1 and 2 leave nothing behind.
    if not name.strip():
        raise _stop("the project name must not be empty", ExitCode.CANNOT_RUN)
    project = Path(name)
    source: Path | None = None
    is_file = (
        _is_path(model) if model_source is None else model_source is ModelSource.FILE
    )
    if is_file:
        source = Path(model)
        if not source.exists():
            raise _stop(f"checkpoint not found: {model}", ExitCode.CANNOT_RUN)
        if not source.is_file():
            raise _stop(f"checkpoint is not a file: {model}", ExitCode.CANNOT_RUN)
    if project.exists() and not project.is_dir():
        raise _stop(f"{name} exists and is not a folder", ExitCode.CANNOT_RUN)
    if project.exists() and not force:
        raise _stop(
            f"{name} already exists; use --force to rewrite its files", ExitCode.FAILED
        )

    # 2. Build and check the config in memory, 3. render it and read the text back.
    recorded = f"models/{source.name}" if source is not None else model
    license_value = UNKNOWN_LICENSE if license_id is None else license_id
    try:
        config = new_deploy_config(
            model=recorded,
            model_license=license_value,
            model_source="file" if source is not None else "name",
        )
        text = render_deploy_yaml(config)
        if parse_deploy_yaml(text) != config:
            raise ConfigError(
                "the rendered deploy.yaml does not read back as the same settings"
            )
    except ConfigError as exc:
        raise _stop(str(exc), ExitCode.CANNOT_RUN) from exc

    warnings = []
    if license_id is None:
        warnings.append(
            ReportWarning(
                id="license_unknown",
                message=(
                    "model_license is UNKNOWN: pass --license <id> or edit deploy.yaml; "
                    "`export` refuses weights whose license is UNKNOWN."
                ),
            )
        )

    if model_source is None and source is None and model.endswith(".pt"):
        warnings.append(
            ReportWarning(
                id="model_treated_as_name",
                message=(
                    f"{model} ends in .pt but there is no file with that name, so it is "
                    "recorded as a LibreYOLO model name (downloaded later, in the container). "
                    "If it is a checkpoint, check the path or pass --model-source file; "
                    "pass --model-source name to silence this."
                ),
            )
        )

    # 4. Only now write.
    created: list[str] = []
    try:
        for folder, line in FOLDERS.items():
            (project / folder).mkdir(parents=True, exist_ok=True)
            (project / folder / "README.md").write_text(line + "\n", encoding="utf-8")
            created.append(f"{folder}/README.md")
        if source is not None:
            dest = project / "models" / source.name
            if not (dest.exists() and dest.samefile(source)):
                shutil.copy2(source, dest)
            created.append(recorded)
        (project / "deploy.yaml").write_text(text, encoding="utf-8")
        created.append("deploy.yaml")
        created.append("reports/init.json")
        init_report = InitReport(
            timestamp=utc_now_iso(),
            project=name,
            model=InitModel(
                source="file" if source is not None else "name", value=recorded
            ),
            created=created,
            warnings=warnings,
            result="pass",
        )
        (project / "reports" / "init.json").write_text(
            init_report.to_json() + "\n", encoding="utf-8"
        )
    except OSError as exc:
        raise _stop(
            f"could not write the project folder: {exc}", ExitCode.CANNOT_RUN
        ) from exc

    typer.echo(f"init: created {name}/ with deploy.yaml for model {recorded}")
    typer.echo(
        f"  put validation images and labels in {name}/data/val, calibration images in {name}/data/calib"
    )
    for w in warnings:
        typer.echo(f"warning: {w.message}", err=True)
    raise typer.Exit(ExitCode.SUCCESS)
