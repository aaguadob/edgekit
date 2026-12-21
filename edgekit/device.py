"""Device detection from /proc/device-tree/model and /etc/nv_tegra_release.

All formats here follow NVIDIA's documentation but are NOT YET CONFIRMED on real
hardware; save real outputs as fixtures when the Jetson arrives.
"""

from __future__ import annotations

import json
import re

from edgekit.probes import Probes
from edgekit.report import SystemInfo

UNKNOWN = "unknown"

MODEL_PATH = "/proc/device-tree/model"
TEGRA_RELEASE_PATH = "/etc/nv_tegra_release"
CUDA_VERSION_PATH = "/usr/local/cuda/version.json"

# L4T -> JetPack. Pairs checked against NVIDIA's release notes (6.0=36.3, 6.1=36.4,
# 6.2=36.4.3). Not yet confirmed: that /etc/nv_tegra_release spells them "3.0", "4.0",
# "4.3". 36.4.4 (JetPack 6.2.1) is left out: only an archive listing supports it.
# A 36.x revision missing here gives jetpack "unknown" but stays supported.
L4T_TO_JETPACK = {
    "36.3.0": "6.0",
    "36.4.0": "6.1",
    "36.4.3": "6.2",
}

SUPPORTED_DEVICES = [
    "Jetson Orin Nano",
    "Jetson Orin NX",
    "Jetson AGX Orin",
]

_FAMILIES = ("orin", "xavier", "thor")


def _device_name(model: str) -> str:
    name = model.replace("\x00", "").strip()
    name = re.sub(r"^NVIDIA\s+", "", name)
    return re.sub(r"\s+Developer Kit$", "", name)


def _family(model: str) -> str:
    low = model.lower()
    return next((f for f in _FAMILIES if f in low), UNKNOWN)


def _l4t(text: str | None) -> str:
    if text is None:
        return UNKNOWN
    m = re.search(r"#\s*R(\d+)\s*\(release\),\s*REVISION:\s*([\d.]+)", text)
    return f"{m.group(1)}.{m.group(2)}" if m else UNKNOWN


def _cuda(text: str | None) -> str:
    if text is None:
        return UNKNOWN
    try:
        version = str(json.loads(text)["cuda"]["version"])
    except (ValueError, KeyError, TypeError):
        return UNKNOWN
    return _major_minor(version)


def _major_minor(version: str) -> str:
    m = re.match(r"(\d+)\.(\d+)", version)
    return f"{m.group(1)}.{m.group(2)}" if m else UNKNOWN


def detect(probes: Probes) -> SystemInfo:
    model = probes.read_file(MODEL_PATH)
    l4t = _l4t(probes.read_file(TEGRA_RELEASE_PATH))
    family = _family(model) if model is not None else UNKNOWN

    trt = probes.run_cmd(["dpkg-query", "-W", "-f=${Version}", "tensorrt"])
    tensorrt = _major_minor(trt.stdout) if trt.returncode == 0 else UNKNOWN

    return SystemInfo(
        device=_device_name(model) if model is not None else UNKNOWN,
        device_family=family,
        supported=family == "orin" and l4t.startswith("36."),
        l4t=l4t,
        jetpack=L4T_TO_JETPACK.get(l4t, UNKNOWN),
        cuda=_cuda(probes.read_file(CUDA_VERSION_PATH)),
        tensorrt=tensorrt,
        python=probes.python_version(),
    )
