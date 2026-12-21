"""JSON Schemas exported from the pydantic models. Regenerate with `python -m edgekit.schemas`.

The pydantic models are the authority; these files are their looser, exported view
(a JSON Schema cannot express every rule, for example duplicate precisions).
"""

from __future__ import annotations

import json
from pathlib import Path

from edgekit.deploy_config import deploy_json_schema
from edgekit.report import BenchReport, EvalReport

SCHEMA_DIR = Path(__file__).parent


def write_schemas() -> list[Path]:
    schemas = {
        "deploy.json": deploy_json_schema(),
        "bench.json": BenchReport.model_json_schema(),
        "eval.json": EvalReport.model_json_schema(),
    }
    written = []
    for name, schema in schemas.items():
        path = SCHEMA_DIR / name
        path.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written
