"""JSON Schemas exported from the pydantic models. Regenerate with `python -m edgekit.schemas`.

The pydantic models are the authority; these files are their looser, exported view
(a JSON Schema cannot express every rule, for example duplicate precisions).
"""

from __future__ import annotations

import json
from pathlib import Path

from edgekit.deploy_config import deploy_json_schema

SCHEMA_DIR = Path(__file__).parent


def write_schemas() -> list[Path]:
    path = SCHEMA_DIR / "deploy.json"
    path.write_text(json.dumps(deploy_json_schema(), indent=2) + "\n", encoding="utf-8")
    return [path]
