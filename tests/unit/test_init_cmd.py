import importlib.abc
import json
import socket
import sys
from collections.abc import Iterator
from pathlib import Path

import jsonschema
import pytest
import yaml
from typer.testing import CliRunner

from edgekit.cli import app
from edgekit.deploy_config import load_deploy_config
from edgekit.report import InitReport
from edgekit.schemas import SCHEMA_DIR

runner = CliRunner()

LEAF_FOLDERS = ["models", "data/val", "data/calib", "engines", "reports"]


@pytest.fixture(autouse=True)
def in_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def init(*args: str) -> tuple[int, str]:
    result = runner.invoke(app, ["init", *args])
    return result.exit_code, result.output


def report(name: str = "demo") -> InitReport:
    return InitReport.model_validate_json(
        Path(name, "reports", "init.json").read_text()
    )


# --- a project is created -----------------------------------------------------


def test_creates_every_folder_with_a_readme_and_a_valid_deploy_yaml() -> None:
    code, _ = init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    assert code == 0
    for folder in LEAF_FOLDERS:
        readme = Path("demo", folder, "README.md")
        assert readme.is_file() and len(readme.read_text().strip().splitlines()) == 1, (
            folder
        )
    schema = json.loads((SCHEMA_DIR / "deploy.json").read_text())
    jsonschema.validate(yaml.safe_load(Path("demo/deploy.yaml").read_text()), schema)
    assert load_deploy_config(Path("demo/deploy.yaml")).model_license == "MIT"


def test_report_lists_what_was_created_and_round_trips() -> None:
    init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    r = report()
    assert r.result == "pass" and r.project == "demo" and r.warnings == []
    assert "deploy.yaml" in r.created and "models/README.md" in r.created
    assert "reports/init.json" in r.created
    assert InitReport.model_validate_json(r.to_json()) == r


def test_local_checkpoint_is_copied_and_referenced(in_tmp: Path) -> None:
    ckpt = in_tmp / "weights" / "my model #1.pt"
    ckpt.parent.mkdir()
    ckpt.write_bytes(b"weights")
    code, _ = init("demo", "--model", str(ckpt), "--license", "MIT")
    assert code == 0
    assert Path("demo/models/my model #1.pt").read_bytes() == b"weights"
    assert load_deploy_config(Path("demo/deploy.yaml")).model == "models/my model #1.pt"
    assert (
        report().model.source == "file" and "models/my model #1.pt" in report().created
    )


def test_a_model_name_is_recorded_without_a_copy() -> None:
    init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    assert load_deploy_config(Path("demo/deploy.yaml")).model == "LibreYOLO9s"
    assert list(Path("demo/models").iterdir()) == [Path("demo/models/README.md")]
    assert report().model.source == "name" and report().model.value == "LibreYOLO9s"


def test_a_bare_name_ending_in_pt_is_a_name_not_a_missing_file() -> None:
    # LibreYOLO model names can end in .pt and are downloaded by name later.
    code, _ = init("demo", "--model", "LibreYOLO9s.pt", "--license", "MIT")
    assert (
        code == 0
        and load_deploy_config(Path("demo/deploy.yaml")).model == "LibreYOLO9s.pt"
    )


# --- no network, no LibreYOLO -------------------------------------------------


class ImportSpy(importlib.abc.MetaPathFinder):
    def __init__(self) -> None:
        self.seen: list[str] = []

    def find_spec(
        self, fullname: str, path: object = None, target: object = None
    ) -> None:
        if fullname.split(".")[0] == "libreyolo":
            self.seen.append(fullname)


@pytest.fixture
def import_spy() -> Iterator[ImportSpy]:
    spy = ImportSpy()
    sys.meta_path.insert(0, spy)
    yield spy
    sys.meta_path.remove(spy)


def test_a_model_name_needs_no_network_and_no_libreyolo_import_attempt(
    monkeypatch: pytest.MonkeyPatch, import_spy: ImportSpy
) -> None:
    def no_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("init touched the network")

    monkeypatch.setattr(socket, "socket", no_network)
    code, _ = init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    assert code == 0
    assert import_spy.seen == [] and "libreyolo" not in sys.modules


# --- license -----------------------------------------------------------------


def test_no_license_gives_unknown_and_a_warning_in_report_and_on_screen() -> None:
    code, text = init("demo", "--model", "LibreYOLO9s")
    assert code == 0  # a warning is not a failure
    assert load_deploy_config(Path("demo/deploy.yaml")).model_license == "UNKNOWN"
    assert [w.id for w in report().warnings] == ["license_unknown"]
    assert "warning" in text.lower() and "UNKNOWN" in text


def test_a_license_removes_the_warning() -> None:
    code, text = init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    assert code == 0 and report().warnings == [] and "warning" not in text.lower()


@pytest.mark.parametrize(
    "value", ["NO", "yes", "null", "on", "123", "a: b # c", "*star"]
)
def test_yaml_hostile_values_stay_strings(value: str) -> None:
    code, _ = init("demo", "--model", value, "--license", value)
    cfg = load_deploy_config(Path("demo/deploy.yaml"))
    assert code == 0 and cfg.model == value and cfg.model_license == value


def test_an_empty_license_exits_2_and_creates_nothing() -> None:
    code, text = init("demo", "--model", "LibreYOLO9s", "--license", "")
    assert code == 2 and "model_license" in text and not Path("demo").exists()


# --- existing folder, --force ---------------------------------------------------


def make_project(model: str = "LibreYOLO9s") -> None:
    assert init("demo", "--model", model, "--license", "MIT")[0] == 0


def test_existing_folder_exits_1_and_changes_nothing() -> None:
    make_project()
    before = Path("demo/deploy.yaml").read_text()
    Path("demo/reports/init.json").unlink()
    code, text = init("demo", "--model", "other", "--license", "MIT")
    assert code == 1 and "--force" in text
    assert Path("demo/deploy.yaml").read_text() == before
    assert not Path("demo/reports/init.json").exists()


def test_force_overwrites_what_init_writes_and_keeps_everything_else() -> None:
    make_project()
    Path("demo/data/val/img.jpg").write_bytes(b"img")
    Path("demo/engines/x.engine").write_bytes(b"engine")
    Path("demo/reports/doctor.json").write_text("{}")
    code, _ = init(
        "demo", "--model", "other-model", "--license", "Apache-2.0", "--force"
    )
    assert code == 0
    cfg = load_deploy_config(Path("demo/deploy.yaml"))
    assert cfg.model == "other-model" and cfg.model_license == "Apache-2.0"
    assert Path("demo/data/val/img.jpg").read_bytes() == b"img"
    assert Path("demo/engines/x.engine").read_bytes() == b"engine"
    assert Path("demo/reports/doctor.json").read_text() == "{}"


def test_force_with_the_checkpoint_already_in_the_project_does_not_fail() -> None:
    Path("w.pt").write_bytes(b"w")
    make_project("w.pt")
    code, _ = init("demo", "--model", "demo/models/w.pt", "--license", "MIT", "--force")
    assert code == 0 and Path("demo/models/w.pt").read_bytes() == b"w"


# --- could not run (exit 2): nothing is created --------------------------------


@pytest.mark.parametrize("model", ["./foo.pt", "models/foo.pt"])
def test_missing_checkpoint_path_exits_2_with_a_clear_message(model: str) -> None:
    code, text = init("demo", "--model", model, "--license", "MIT")
    assert code == 2 and model in text and "not found" in text
    assert not Path("demo").exists()


def test_a_folder_given_as_checkpoint_exits_2(in_tmp: Path) -> None:
    (in_tmp / "dir.pt").mkdir()
    code, text = init("demo", "--model", "./dir.pt", "--license", "MIT")
    assert code == 2 and "not a file" in text and not Path("demo").exists()


def test_a_project_name_that_is_an_existing_file_exits_2() -> None:
    Path("demo").write_text("i am a file")
    code, text = init("demo", "--model", "LibreYOLO9s", "--license", "MIT", "--force")
    assert (
        code == 2
        and "not a folder" in text
        and Path("demo").read_text() == "i am a file"
    )


def test_an_empty_project_name_exits_2() -> None:
    code, _ = init("", "--model", "LibreYOLO9s")
    assert code == 2


def test_model_is_required() -> None:
    code, _ = init("demo")
    assert code == 2 and not Path("demo").exists()


# --- model_source (approved schema change) --------------------------------------


def source_in_yaml() -> str:
    return load_deploy_config(Path("demo/deploy.yaml")).model_source


def test_the_rule_sets_model_source_in_deploy_yaml_and_the_report(in_tmp: Path) -> None:
    (in_tmp / "w.pt").write_bytes(b"w")
    init("demo", "--model", "w.pt", "--license", "MIT")
    assert source_in_yaml() == "file" and report().model.source == "file"
    init("other", "--model", "LibreYOLO9s", "--license", "MIT")
    other = load_deploy_config(Path("other/deploy.yaml"))
    assert other.model_source == "name" and report("other").model.source == "name"


def test_model_source_name_overrides_a_slash_so_hub_style_ids_work() -> None:
    code, _ = init(
        "demo", "--model", "org/model", "--model-source", "name", "--license", "MIT"
    )
    assert code == 0 and source_in_yaml() == "name"
    assert load_deploy_config(Path("demo/deploy.yaml")).model == "org/model"
    assert list(Path("demo/models").iterdir()) == [Path("demo/models/README.md")]
    assert report().model.source == "name" and report().warnings == []


def test_model_source_name_overrides_an_existing_file(in_tmp: Path) -> None:
    (in_tmp / "w.pt").write_bytes(b"w")
    code, _ = init(
        "demo", "--model", "w.pt", "--model-source", "name", "--license", "MIT"
    )
    assert code == 0 and source_in_yaml() == "name"
    assert list(Path("demo/models").iterdir()) == [Path("demo/models/README.md")]


def test_model_source_file_makes_a_missing_bare_name_exit_2() -> None:
    code, text = init(
        "demo", "--model", "LibreYOLO9s", "--model-source", "file", "--license", "MIT"
    )
    assert code == 2 and "not found" in text and not Path("demo").exists()


def test_model_source_file_copies_an_existing_checkpoint(in_tmp: Path) -> None:
    (in_tmp / "w.pt").write_bytes(b"w")
    code, _ = init(
        "demo", "--model", "w.pt", "--model-source", "file", "--license", "MIT"
    )
    assert code == 0 and source_in_yaml() == "file"
    assert Path("demo/models/w.pt").read_bytes() == b"w"


def test_an_invalid_model_source_exits_2_and_creates_nothing() -> None:
    code, _ = init(
        "demo", "--model", "LibreYOLO9s", "--model-source", "maybe", "--license", "MIT"
    )
    assert code == 2 and not Path("demo").exists()


def test_pt_name_without_a_file_warns_in_report_and_on_screen() -> None:
    code, text = init("demo", "--model", "yolo9s.pt", "--license", "MIT")
    assert code == 0 and source_in_yaml() == "name"
    assert [w.id for w in report().warnings] == ["model_treated_as_name"]
    assert "model_treated_as_name" in text or "yolo9s.pt" in text
    assert "no file" in text


def test_no_model_treated_as_name_warning_for_a_name_without_pt() -> None:
    code, text = init("demo", "--model", "LibreYOLO9s", "--license", "MIT")
    assert code == 0 and report().warnings == [] and "no file" not in text


def test_the_warning_also_applies_when_model_source_name_is_given() -> None:
    # All three conditions hold (.pt, no such file, recorded as a name).
    code, _ = init(
        "demo", "--model", "yolo9s.pt", "--model-source", "name", "--license", "MIT"
    )
    assert code == 0
    assert [w.id for w in report().warnings] == ["model_treated_as_name"]


def test_no_model_treated_as_name_warning_for_a_real_checkpoint(in_tmp: Path) -> None:
    (in_tmp / "w.pt").write_bytes(b"w")
    init("demo", "--model", "w.pt", "--license", "MIT")
    assert report().warnings == []


def test_the_model_treated_as_name_warning_comes_with_the_license_warning() -> None:
    init("demo", "--model", "yolo9s.pt")
    assert [w.id for w in report().warnings] == [
        "license_unknown",
        "model_treated_as_name",
    ]
