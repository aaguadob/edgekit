"""The clean decision. See SPEC.md, section "clean".

Pure: it receives one record per engine and returns keep or delete for each, with the
reason. It never touches files or Docker. An engine is judged by its `production_clocks`
bench run only.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from edgekit.decisions import exceeds
from edgekit.deploy_config import CleanConfig

THROTTLED_REASON = "measurement invalid: thermal throttling"


@dataclass(frozen=True)
class CleanRun:
    """One bench run: p99 model-only latency under one clocks condition."""

    clocks: Literal["locked", "default"]
    p99_ms: float
    throttled: bool


@dataclass(frozen=True)
class EngineRecord:
    engine: str  # path, unique
    device: str
    tensorrt: str
    val_hash: str  # content hash of the validation data
    classes: tuple[str, ...]
    power_mode: str
    fixed: dict[str, Any]  # the clean.fixed fields; values may be lists
    runs: tuple[CleanRun, ...]  # empty = no bench report
    map50_95: float | None  # None = no eval report
    chosen: bool  # the engine in the latest deploy report


@dataclass(frozen=True)
class CleanVerdict:
    engine: str
    action: Literal["keep", "delete"]
    reason: str
    dominated_by: str | None = None  # set when action is delete


def group_key(record: EngineRecord) -> str:
    """Engines are compared only when this is equal."""
    return json.dumps(
        [
            record.device,
            record.tensorrt,
            record.val_hash,
            list(record.classes),
            record.power_mode,
            record.fixed,
        ],
        sort_keys=True,
    )


def dominates(
    b_p99: float, b_map: float, a_p99: float, a_map: float, margins: CleanConfig
) -> bool:
    """B dominates A: at least as fast and as accurate, and clearly better on one."""
    if b_p99 > a_p99 or b_map < a_map:
        return False
    return exceeds(a_p99 - b_p99, margins.latency_margin * a_p99) or exceeds(
        b_map - a_map, margins.acc_margin
    )


@dataclass(frozen=True)
class _Measured:
    record: EngineRecord
    p99: float
    map50_95: float


def _validate(records: Sequence[EngineRecord], margins: CleanConfig) -> None:
    paths = [r.engine for r in records]
    dupes = sorted({p for p in paths if paths.count(p) > 1})
    if dupes:
        raise ValueError(f"engine listed more than once: {dupes}")
    for r in records:
        if set(r.fixed) != set(margins.fixed):
            raise ValueError(
                f"{r.engine}: fixed fields {sorted(r.fixed)} do not match "
                f"clean.fixed {sorted(margins.fixed)}"
            )
        if len({run.clocks for run in r.runs}) != len(r.runs):
            raise ValueError(f"{r.engine}: more than one run for a clocks condition")


def _unmeasurable(record: EngineRecord, clocks: str) -> str | None:
    """Why this engine cannot be compared (so it is kept), or None."""
    if not record.runs:
        return "missing measurement: no bench report"
    run = next((r for r in record.runs if r.clocks == clocks), None)
    if run is None:
        return f"missing measurement: no {clocks}-clocks bench run"
    if record.map50_95 is None:
        return "missing measurement: no eval report"
    if run.throttled:
        return THROTTLED_REASON
    return None


def decide_clean(
    records: Sequence[EngineRecord],
    margins: CleanConfig,
    production_clocks: Literal["locked", "default"],
    dominates_fn: Callable[..., bool] = dominates,
) -> list[CleanVerdict]:
    _validate(records, margins)
    out: dict[str, CleanVerdict] = {}
    groups: dict[str, list[_Measured]] = {}
    for r in records:
        why = _unmeasurable(r, production_clocks)
        if why is not None:
            out[r.engine] = CleanVerdict(r.engine, "keep", why)
            continue
        run = next(x for x in r.runs if x.clocks == production_clocks)
        assert r.map50_95 is not None
        groups.setdefault(group_key(r), []).append(_Measured(r, run.p99_ms, r.map50_95))

    for members in groups.values():

        def beats(b: _Measured, a: _Measured) -> bool:
            return dominates_fn(b.p99, b.map50_95, a.p99, a.map50_95, margins)

        undominated = [m for m in members if not any(beats(o, m) for o in members)]
        for m in members:
            dominators = [u for u in undominated if beats(u, m)]
            if m.record.chosen:
                note = (
                    " (dominated, but kept)"
                    if any(beats(o, m) for o in members)
                    else ""
                )
                out[m.record.engine] = CleanVerdict(
                    m.record.engine, "keep", f"chosen by the latest deploy{note}"
                )
            elif dominators:
                best = min(
                    dominators, key=lambda d: (d.p99, -d.map50_95, d.record.engine)
                )
                reason = (
                    f"dominated by {best.record.engine} "
                    f"(p99 {best.p99:g} ms vs {m.p99:g} ms, "
                    f"mAP {best.map50_95:g} vs {m.map50_95:g})"
                )
                out[m.record.engine] = CleanVerdict(
                    m.record.engine, "delete", reason, best.record.engine
                )
            else:
                out[m.record.engine] = CleanVerdict(
                    m.record.engine, "keep", "not dominated"
                )
    return [out[path] for path in sorted(out)]
