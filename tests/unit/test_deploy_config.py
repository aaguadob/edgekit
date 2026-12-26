import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

from edgekit.deploy_config import (
    ConfigError,
    DeployConfig,
    deploy_json_schema,
    load_deploy_config,
    parse_deploy_yaml,
    render_deploy_yaml,
)
from edgekit.schemas import SCHEMA_DIR

# The SPEC.md template, as plain data.
SPEC_TEMPLATE: dict[str, Any] = {
    "model": "models/LibreYOLO9s.pt",
    "model_source": "file",
    "model_license": "MIT",
    "imgsz": 640,
    "val_data": "data/val",
    "calib_data": "data/calib",
    "precisions": ["fp16", "int8"],
    "latency_target_ms": 20,
    "max_acc_drop": 1.0,
    "power_mode": "MAXN",
    "noise": {"latency_margin": 0.05, "acc_margin": 0.2},
    "clean": {"fixed": ["imgsz"]},
}


def parse(data: dict[str, Any]) -> DeployConfig:
    return parse_deploy_yaml(yaml.safe_dump(data))


def reject(data: dict[str, Any]) -> str:
    with pytest.raises(ConfigError) as exc:
        parse(data)
    return str(exc.value)


def changed(**changes: Any) -> dict[str, Any]:
    return {**SPEC_TEMPLATE, **changes}


def without(*keys: str) -> dict[str, Any]:
    return {k: v for k, v in SPEC_TEMPLATE.items() if k not in keys}


# --- valid -------------------------------------------------------------------


def test_the_spec_template_loads() -> None:
    cfg = parse(SPEC_TEMPLATE)
    assert cfg.imgsz == 640 and cfg.precisions == ["fp16", "int8"]
    assert cfg.clean.fixed == ["imgsz"] and cfg.noise.latency_margin == 0.05


def test_unknown_license_is_a_valid_value_export_refuses_it_later() -> None:
    assert parse(changed(model_license="UNKNOWN")).model_license == "UNKNOWN"


def test_clean_section_is_optional_and_defaults_to_the_spec_values() -> None:
    cfg = parse(without("clean"))
    assert cfg.clean.fixed == ["imgsz"]


# --- invalid: each message names the field ------------------------------------


@pytest.mark.parametrize("field", ["model", "imgsz", "latency_target_ms", "precisions"])
def test_missing_required_field_is_named(field: str) -> None:
    msg = reject(without(field))
    assert field in msg and "required" in msg


@pytest.mark.parametrize("value", [-1, 0])
def test_non_positive_latency_is_rejected_with_the_field_and_the_rule(
    value: int,
) -> None:
    msg = reject(changed(latency_target_ms=value))
    assert "latency_target_ms" in msg and "must be > 0" in msg and "0.0" not in msg


def test_negative_max_acc_drop_is_rejected() -> None:
    assert "max_acc_drop" in reject(changed(max_acc_drop=-0.1))


def test_zero_imgsz_is_rejected() -> None:
    assert "imgsz" in reject(changed(imgsz=0))


def test_unknown_precision_is_rejected() -> None:
    msg = reject(changed(precisions=["fp16", "fp32"]))
    assert (
        "precisions" in msg and "fp16" in msg and "int8" in msg
    )  # names the allowed values


def test_empty_and_duplicate_precisions_are_rejected() -> None:
    assert "precisions" in reject(changed(precisions=[]))
    assert "precisions" in reject(changed(precisions=["int8", "int8"]))


@pytest.mark.parametrize("margin", ["latency_margin", "acc_margin"])
def test_negative_margins_are_rejected(margin: str) -> None:
    noise = {**SPEC_TEMPLATE["noise"], margin: -0.1}
    assert margin in reject(changed(noise=noise))


def test_unknown_key_is_rejected_so_a_typo_does_not_pass_silently() -> None:
    msg = reject({**SPEC_TEMPLATE, "latency_target": 20})
    assert "latency_target" in msg and "not a known field" in msg


def test_clean_fixed_must_name_real_fields() -> None:
    msg = reject(changed(clean={**SPEC_TEMPLATE["clean"], "fixed": ["nonsense"]}))
    assert "clean" in msg and "nonsense" in msg


def test_an_empty_string_is_rejected() -> None:
    for field in ("model", "model_license", "val_data", "calib_data", "power_mode"):
        assert field in reject(changed(**{field: ""})), field


def test_a_boolean_or_number_is_not_silently_turned_into_a_string() -> None:
    msg = reject(changed(model_license=False))
    assert (
        "model_license" in msg and "quote" in msg
    )  # tells the user how to fix NO / null
    assert "model" in reject(changed(model=123))


def test_all_problems_are_listed_at_once() -> None:
    msg = reject(changed(latency_target_ms=-1, imgsz=0, precisions=["fp32"]))
    assert all(f in msg for f in ("latency_target_ms", "imgsz", "precisions"))


# --- loader errors -----------------------------------------------------------


def test_loader_reads_a_file(tmp_path: Path) -> None:
    f = tmp_path / "deploy.yaml"
    f.write_text(yaml.safe_dump(SPEC_TEMPLATE))
    assert load_deploy_config(f).model == "models/LibreYOLO9s.pt"


def test_missing_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_deploy_config(tmp_path / "nope.yaml")


def test_invalid_yaml_is_a_config_error(tmp_path: Path) -> None:
    f = tmp_path / "deploy.yaml"
    f.write_text("model: [unclosed\n")
    with pytest.raises(ConfigError, match="YAML"):
        load_deploy_config(f)


def test_a_list_instead_of_a_mapping_is_a_config_error(tmp_path: Path) -> None:
    f = tmp_path / "deploy.yaml"
    f.write_text("- a\n- b\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_deploy_config(f)


# --- rendering ---------------------------------------------------------------


def test_rendered_template_round_trips_and_keeps_the_spec_comments() -> None:
    cfg = DeployConfig.from_template(
        model="models/x.pt", model_license="MIT", model_source="file"
    )
    text = render_deploy_yaml(cfg)
    assert parse_deploy_yaml(text) == cfg
    assert "# p99, model only" in text and "# mAP50-95 points" in text
    assert cfg.model_dump() == parse(changed(model="models/x.pt")).model_dump()


@pytest.mark.parametrize(
    "value",
    [
        "NO",
        "yes",
        "null",
        "on",
        "123",
        "a: b # c",
        "*star",
        "path with space #1/x.pt",
        "ünï",
        "'q'",
    ],
)
def test_hostile_strings_survive_rendering_unchanged(value: str) -> None:
    cfg = DeployConfig.from_template(
        model=value, model_license=value, model_source="name"
    )
    back = parse_deploy_yaml(render_deploy_yaml(cfg))
    assert back.model == value and back.model_license == value


def test_rendered_numbers_look_like_the_spec_template() -> None:
    cfg = DeployConfig.from_template(
        model="m", model_license="MIT", model_source="file"
    )
    text = render_deploy_yaml(cfg)
    assert "latency_target_ms: 20  #" in text and "max_acc_drop: 1.0  #" in text
    fractional = cfg.model_copy(update={"latency_target_ms": 12.5})
    assert "latency_target_ms: 12.5  #" in render_deploy_yaml(fractional)


# --- JSON Schema -------------------------------------------------------------


def committed_schema() -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / "deploy.json").read_text())  # type: ignore[no-any-return]


def test_committed_schema_matches_the_model() -> None:
    assert committed_schema() == deploy_json_schema()


def test_rendered_yaml_validates_against_the_committed_schema() -> None:
    cfg = DeployConfig.from_template(
        model="models/x.pt", model_license="MIT", model_source="file"
    )
    instance = yaml.safe_load(render_deploy_yaml(cfg))
    jsonschema.validate(instance, committed_schema())


@pytest.mark.parametrize(
    "bad",
    [
        changed(latency_target_ms=-1),
        {**SPEC_TEMPLATE, "latency_target": 20},
        changed(precisions=["fp32"]),
        without("model"),
    ],
)
def test_the_schema_rejects_what_it_can_express(bad: dict[str, Any]) -> None:
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, committed_schema())


# --- model_source (approved schema change) --------------------------------------


def test_model_source_is_required() -> None:
    assert "model_source" in reject(without("model_source"))


@pytest.mark.parametrize("value", ["maybe", "File", "", None, True])
def test_model_source_must_be_file_or_name(value: object) -> None:
    assert "model_source" in reject(changed(model_source=value))


@pytest.mark.parametrize("value", ["file", "name"])
def test_model_source_accepts_file_and_name(value: str) -> None:
    assert parse(changed(model_source=value)).model_source == value


def test_model_source_is_rendered_and_round_trips() -> None:
    cfg = DeployConfig.from_template(
        model="LibreYOLO9s.pt", model_license="MIT", model_source="name"
    )
    text = render_deploy_yaml(cfg)
    assert 'model_source: "name"' in text and parse_deploy_yaml(text) == cfg


# --- production_clocks (approved schema change, task 03) -------------------------


def test_production_clocks_defaults_to_locked() -> None:
    assert parse(SPEC_TEMPLATE).production_clocks == "locked"


@pytest.mark.parametrize("value", ["locked", "default"])
def test_production_clocks_accepts_locked_and_default(value: str) -> None:
    assert parse(changed(production_clocks=value)).production_clocks == value


@pytest.mark.parametrize("value", ["fast", "", None, True])
def test_production_clocks_rejects_other_values(value: object) -> None:
    assert "production_clocks" in reject(changed(production_clocks=value))


def test_production_clocks_is_rendered_and_round_trips() -> None:
    cfg = DeployConfig.from_template(
        model="m", model_license="MIT", model_source="name"
    ).model_copy(update={"production_clocks": "default"})
    text = render_deploy_yaml(cfg)
    assert 'production_clocks: "default"' in text and parse_deploy_yaml(text) == cfg
    fresh = render_deploy_yaml(
        DeployConfig.from_template(model="m", model_license="MIT", model_source="name")
    )
    assert 'production_clocks: "locked"' in fresh


def test_noise_section_is_optional_and_defaults_to_the_spec_values() -> None:
    cfg = parse(without("noise"))
    assert (cfg.noise.latency_margin, cfg.noise.acc_margin) == (0.05, 0.2)


def test_margins_are_no_longer_accepted_inside_clean() -> None:
    # they moved to the top-level noise section; a stale file must fail loudly
    msg = reject(changed(clean={"fixed": ["imgsz"], "latency_margin": 0.05}))
    assert "latency_margin" in msg and "not a known field" in msg


def test_noise_rejects_an_unknown_key() -> None:
    msg = reject(changed(noise={"latency_margin": 0.05, "acc": 1}))
    assert "acc" in msg and "not a known field" in msg


def test_noise_round_trips_through_the_rendered_yaml() -> None:
    cfg = parse(changed(noise={"latency_margin": 0.1, "acc_margin": 0.5}))
    again = parse_deploy_yaml(render_deploy_yaml(cfg))
    assert again.noise == cfg.noise and "\nnoise:" in render_deploy_yaml(cfg)


def test_clean_fixed_accepts_only_model_and_imgsz() -> None:
    assert parse(changed(clean={"fixed": ["model", "imgsz"]})).clean.fixed == [
        "model",
        "imgsz",
    ]
    assert parse(changed(clean={"fixed": []})).clean.fixed == []


@pytest.mark.parametrize(
    "field", ["precisions", "noise", "clean", "power_mode", "nonsense"]
)
def test_clean_fixed_rejects_anything_else_and_names_the_allowed_fields(
    field: str,
) -> None:
    msg = reject(changed(clean={"fixed": [field]}))
    assert "model and imgsz" in msg and field in msg


def test_clean_fixed_rejects_a_repeated_field() -> None:
    assert "only once" in reject(changed(clean={"fixed": ["imgsz", "imgsz"]}))
