"""Hardware tests run only on a Jetson; anywhere else they are skipped, not failed."""

from __future__ import annotations

from pathlib import Path

import pytest

MODEL = Path("/proc/device-tree/model")
ON_JETSON = MODEL.exists() and "jetson" in MODEL.read_text(errors="replace").lower()


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if ON_JETSON:
        return
    skip = pytest.mark.skip(reason="needs a Jetson (/proc/device-tree/model)")
    for item in items:
        if "jetson" in item.keywords:
            item.add_marker(skip)
