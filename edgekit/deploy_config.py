"""deploy.yaml: the single definition. `export`, `bench`, `eval`, `deploy` and `clean`
all load it through DeployConfig. Fields follow SPEC.md, section "init"; do not add
fields without asking (report and config formats are contracts)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class ConfigError(Exception):
    """deploy.yaml is missing, unreadable or invalid; the message names each field."""


FIXED_ALLOWED = ("model", "imgsz")


class CleanConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fixed: list[str] = Field(default_factory=lambda: ["imgsz"])

    @field_validator("fixed")
    @classmethod
    def _fixed_is_allowlisted(cls, value: list[str]) -> list[str]:
        unknown = [f for f in value if f not in FIXED_ALLOWED]
        if unknown:
            raise ValueError(
                f"fixed may only name {' and '.join(FIXED_ALLOWED)}, not {unknown}"
            )
        if len(set(value)) != len(value):
            raise ValueError("each field may be listed only once")
        return value


class NoiseConfig(BaseModel):
    """Differences smaller than these are noise. Used by both deploy and clean."""

    model_config = ConfigDict(extra="forbid")

    latency_margin: float = Field(default=0.05, ge=0)
    acc_margin: float = Field(default=0.2, ge=0)


class DeployConfig(BaseModel):
    # model_license starts with "model_", which pydantic reserves by default.
    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model: str = Field(min_length=1)
    model_source: Literal["file", "name"]
    model_license: str = Field(min_length=1)
    imgsz: int = Field(gt=0)
    val_data: str = Field(min_length=1)
    calib_data: str = Field(min_length=1)
    precisions: list[Literal["fp16", "int8"]] = Field(min_length=1)
    latency_target_ms: float = Field(gt=0)
    max_acc_drop: float = Field(ge=0)
    power_mode: str = Field(min_length=1)
    production_clocks: Literal["locked", "default"] = "locked"
    noise: NoiseConfig = Field(default_factory=NoiseConfig)
    clean: CleanConfig = Field(default_factory=CleanConfig)

    @field_validator("precisions")
    @classmethod
    def _no_duplicate_precisions(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("each precision may be listed only once")
        return value

    @classmethod
    def from_template(
        cls, model: str, model_license: str, model_source: Literal["file", "name"]
    ) -> DeployConfig:
        """The SPEC.md template with the given model, its source and license."""
        return cls(
            model=model,
            model_source=model_source,
            model_license=model_license,
            imgsz=640,
            val_data="data/val",
            calib_data="data/calib",
            precisions=["fp16", "int8"],
            latency_target_ms=20,
            max_acc_drop=1.0,
            power_mode="MAXN",
        )


def new_deploy_config(
    model: str, model_license: str, model_source: Literal["file", "name"]
) -> DeployConfig:
    """The SPEC.md template for a new project; invalid values raise ConfigError."""
    try:
        return DeployConfig.from_template(
            model=model, model_license=model_license, model_source=model_source
        )
    except ValidationError as exc:
        raise ConfigError(_format("deploy.yaml", exc)) from exc


def _describe(err: Any) -> str:
    ctx = err.get("ctx", {})
    kind = err["type"]
    if kind == "missing":
        return "is required"
    if kind == "extra_forbidden":
        return "is not a known field"
    if kind == "greater_than":
        return f"must be > {ctx['gt']:g}"
    if kind == "greater_than_equal":
        return f"must be >= {ctx['ge']:g}"
    if kind == "string_type":
        return "must be text (put quotes around values such as NO, yes or null)"
    if kind in ("string_too_short", "too_short"):
        return "must not be empty"
    if kind == "literal_error":
        return f"must be {ctx['expected']}"
    msg = str(err["msg"])
    return msg.removeprefix("Value error, ")


def _format(source: str, exc: ValidationError) -> str:
    lines = [f"{source} is invalid:"]
    for err in exc.errors():
        field = ".".join(str(part) for part in err["loc"]) or "(whole file)"
        lines.append(f"  {field}: {_describe(err)}")
    return "\n".join(lines)


def parse_deploy_yaml(text: str, source: str = "deploy.yaml") -> DeployConfig:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{source} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{source} must be a mapping of settings (field: value)")
    try:
        return DeployConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format(source, exc)) from exc


def load_deploy_config(path: Path) -> DeployConfig:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} not found") from exc
    except OSError as exc:
        raise ConfigError(f"{path} cannot be read: {exc}") from exc
    return parse_deploy_yaml(text, source=str(path))


def deploy_json_schema() -> dict[str, Any]:
    return DeployConfig.model_json_schema()


def _j(value: object) -> str:
    # A JSON value is valid YAML, and a JSON string is a valid double-quoted YAML string,
    # so NO, null, 123, "a: b # c" and "*x" all stay strings (and numbers stay numbers).
    return json.dumps(value, ensure_ascii=False)


def _whole(value: float) -> str:
    """20.0 as 20 (the SPEC template writes latency_target_ms: 20), 12.5 as 12.5."""
    return _j(int(value) if value.is_integer() else value)


def render_deploy_yaml(cfg: DeployConfig) -> str:
    """deploy.yaml text with the SPEC.md comments; every value is written via JSON."""
    c = cfg.clean
    n = cfg.noise
    return (
        f"model: {_j(cfg.model)}\n"
        f"model_source: {_j(cfg.model_source)}  # file: a checkpoint in this folder; name: a LibreYOLO model name\n"
        f"model_license: {_j(cfg.model_license)}  # license of these weights, checked by export\n"
        f"imgsz: {_j(cfg.imgsz)}\n"
        f"val_data: {_j(cfg.val_data)}\n"
        f"calib_data: {_j(cfg.calib_data)}\n"
        f"precisions: {_j(cfg.precisions)}\n"
        f"latency_target_ms: {_whole(cfg.latency_target_ms)}  # p99, model only\n"
        f"max_acc_drop: {_j(cfg.max_acc_drop)}  # mAP50-95 points vs the reference model\n"
        f"power_mode: {_j(cfg.power_mode)}  # recorded and checked by bench\n"
        f"production_clocks: {_j(cfg.production_clocks)}  # clocks condition deploy and clean judge engines by: locked | default\n"
        "noise:  # differences smaller than these are noise, in deploy and in clean\n"
        f"  latency_margin: {_j(n.latency_margin)}  # 5%: deploy needs p99 <= target x (1 - this); clean treats smaller latency differences as noise\n"
        f"  acc_margin: {_j(n.acc_margin)}  # mAP50-95 points: smaller accuracy differences are noise\n"
        "clean:\n"
        f"  fixed: {_j(c.fixed)}  # fields that must match for engines to be compared\n"
    )
