"""Loading and validating the limits file (limites.json)."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from batch_model_gate.core.rules import AXES
from batch_model_gate.errors import LimitsError

MAX_BYTES = 1 << 20
_KNOWN = {
    "timeout_s",
    "max_triangles",
    "scale_reference",
    "up_axis",
    "pivot_tolerance_m",
    "weld_distance",
    "max_islands",
    "open_edges_allowed",
    "models",
}
PIVOTS = ("base-centre", "base-corner")
_MODEL_KEYS = {"class", "static", "movable", "pivot", "pivot_tolerance_m", "max_islands"}
_SCALE_DEFAULT = {"min_m": 0.01, "max_m": 100.0, "scale_tolerance": 0.001}


@dataclass(frozen=True)
class Limits:
    """Normalised limits plus the sha256 of the raw file."""

    data: dict[str, Any]
    sha256: str


def _number(value: Any, name: str, maximum: float | None = None) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value <= 0
    ):
        raise LimitsError(f"'{name}' must be a positive number")
    if maximum is not None and value > maximum:
        raise LimitsError(f"'{name}' must be at most {maximum}")
    return value


def _triangles(value: Any) -> dict[str, int]:
    if not isinstance(value, dict) or "default" not in value:
        raise LimitsError("'max_triangles' must be an object with a 'default' key")
    out: dict[str, int] = {}
    for level, cap in value.items():
        if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
            raise LimitsError(f"'max_triangles.{level[:40]}' must be a positive integer")
        out[level] = cap
    return out


def _scale(value: Any) -> dict[str, float]:
    if not isinstance(value, dict) or set(value) - set(_SCALE_DEFAULT):
        raise LimitsError("'scale_reference' has unknown keys")
    out = {k: _number(value.get(k, d), f"scale_reference.{k}") for k, d in _SCALE_DEFAULT.items()}
    if out["min_m"] > out["max_m"]:
        raise LimitsError("'scale_reference.min_m' must not exceed 'max_m'")
    return out


def _axis(value: Any) -> str:
    if not isinstance(value, str) or value not in AXES:
        raise LimitsError("'up_axis' must be X, Y or Z")
    return value


def _islands(value: Any, name: str = "max_islands") -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise LimitsError(f"'{name}' must be an integer of at least 1")
    return value


def _str_list(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise LimitsError(f"'{name}' must be a list of strings")
    return list(value)


def _models(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        raise LimitsError("'models' must be an object")
    out: dict[str, dict[str, Any]] = {}
    for name, decl in value.items():
        if not isinstance(decl, dict) or set(decl) - _MODEL_KEYS:
            raise LimitsError(f"bad declaration for model '{name[:60]}'")
        model_class = decl.get("class", "default")
        static = decl.get("static", False)
        if not isinstance(model_class, str) or not isinstance(static, bool):
            raise LimitsError(f"bad class or static flag for model '{name[:60]}'")
        pivot = decl.get("pivot", PIVOTS[0])
        if pivot not in PIVOTS:
            raise LimitsError(f"'pivot' of model '{name[:60]}' must be one of {', '.join(PIVOTS)}")
        out[name] = {
            "class": model_class,
            "static": static,
            "movable": _str_list(decl.get("movable", []), "movable"),
            "pivot": pivot,
        }
        if "pivot_tolerance_m" in decl:
            out[name]["pivot_tolerance_m"] = _number(
                decl["pivot_tolerance_m"], "models.pivot_tolerance_m"
            )
        if "max_islands" in decl:
            out[name]["max_islands"] = _islands(decl["max_islands"], "models.max_islands")
    return out


def parse_limits(raw: bytes) -> Limits:
    """Validate raw limits bytes (at most 1 MiB) and apply defaults.

    Raises:
        LimitsError: when the content is not valid.
    """
    if len(raw) > MAX_BYTES:
        raise LimitsError("limits file is larger than 1048576 bytes")
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        raise LimitsError("limits file is not valid JSON") from None
    if not isinstance(doc, dict):
        raise LimitsError("limits file must contain a JSON object")
    unknown = sorted(set(doc) - _KNOWN)
    if unknown:
        raise LimitsError(f"unknown limits key '{unknown[0][:60]}'")
    data: dict[str, Any] = {
        "timeout_s": _number(doc.get("timeout_s", 60), "timeout_s", 3600),
        "max_triangles": _triangles(doc.get("max_triangles")),
        "scale_reference": _scale(doc.get("scale_reference", {})),
        "up_axis": _axis(doc.get("up_axis", "Z")),
        "pivot_tolerance_m": _number(doc.get("pivot_tolerance_m", 0.01), "pivot_tolerance_m"),
        "weld_distance": _number(doc.get("weld_distance", 0.0001), "weld_distance"),
        "max_islands": _islands(doc.get("max_islands", 1)),
        "open_edges_allowed": _str_list(doc.get("open_edges_allowed", []), "open_edges_allowed"),
        "models": _models(doc.get("models", {})),
    }
    return Limits(data, hashlib.sha256(raw).hexdigest())


def load_limits(path: str | Path) -> Limits:
    """Read and validate a limits file.

    Raises:
        LimitsError: when the file cannot be read or is invalid.
    """
    target = Path(path)
    try:
        size = target.stat().st_size
        if size > MAX_BYTES:
            raise LimitsError("limits file is larger than 1048576 bytes")
        raw = target.read_bytes()
    except OSError:
        raise LimitsError("cannot read the limits file") from None
    return parse_limits(raw)
