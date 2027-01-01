"""Runs one Blender process per model with a timeout and collects measurements."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from batch_model_gate.core.rules import Check, evaluate
from batch_model_gate.errors import BatchError, MeasurementError
from batch_model_gate.limits import Limits
from batch_model_gate.report import ModelResult

MODEL_EXTENSIONS = frozenset({".fbx", ".glb", ".gltf", ".obj"})
MARKER = "MODEL_GATE_JSON:"
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
MAX_MODELS = 10_000
SCRIPT_EXIT_CODE = 3
MEASURE_SCRIPT = Path(__file__).parent / "blender" / "measure.py"
Runner = Callable[..., "subprocess.CompletedProcess[bytes]"]


def discover(root: Path) -> list[Path]:
    """Return the model files under ``root`` sorted by relative POSIX path."""
    found = [
        p
        for p in root.rglob("*")
        if p.suffix.lower() in MODEL_EXTENSIONS and p.is_file() and not p.is_symlink()
    ]
    if len(found) > MAX_MODELS:
        raise BatchError("more than 10000 models in the folder")
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


def sha256_file(path: Path) -> str:
    """Return the sha256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_command(
    blender: str, model: Path, weld: float, renders_dir: Path | None = None
) -> list[str]:
    """Build the Blender command line (factory startup, exit code 3 on script errors)."""
    cmd = [
        blender,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        str(SCRIPT_EXIT_CODE),
        "--python",
        str(MEASURE_SCRIPT),
        "--",
        str(model),
        "--weld",
        repr(weld),
    ]
    if renders_dir is not None:
        cmd += ["--renders", str(renders_dir)]
    return cmd


def measure_model(
    blender: str,
    model: Path,
    timeout_s: float,
    renders_dir: Path | None = None,
    weld: float = 0.0001,
    runner: Runner = subprocess.run,
) -> tuple[dict[str, Any] | None, str | None]:
    """Run Blender on one model; return ``(measurement, None)`` or ``(None, reason)``."""
    cmd = build_command(blender, model, weld, renders_dir)
    try:
        proc = runner(
            cmd,
            capture_output=True,
            timeout=timeout_s,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return None, f"timeout after {timeout_s}s"
    except OSError:
        return None, "cannot start the Blender executable"
    if proc.returncode != 0:
        return None, f"blender exit code {proc.returncode}"
    if len(proc.stdout) > MAX_OUTPUT_BYTES:
        return None, "blender output too large"
    text = proc.stdout.decode("utf-8", errors="replace")
    lines = [line for line in text.splitlines() if line.startswith(MARKER)]
    if not lines:
        return None, "no measurement in the Blender output"
    try:
        data = json.loads(lines[-1][len(MARKER) :])
    except (ValueError, RecursionError):
        return None, "measurement is not valid JSON"
    if not isinstance(data, dict):
        return None, "measurement is not a JSON object"
    return data, None


def _relative(root: Path, item: Path) -> str:
    target = item if item.is_absolute() else root / item
    try:
        return target.resolve().relative_to(root).as_posix()
    except ValueError:
        raise BatchError("model is outside the checked folder") from None


def check_models(
    root: Path,
    files: Iterable[Path],
    limits: Limits,
    blender: str,
    renders_dir: Path | None = None,
    runner: Runner = subprocess.run,
) -> list[ModelResult]:
    """Measure and evaluate every model; the order of ``files`` does not matter.

    A failure to measure one model never stops the batch. Input files are only read.
    """
    root = root.resolve()
    rels = sorted({_relative(root, Path(f)) for f in files})
    timeout = float(limits.data["timeout_s"])
    weld = float(limits.data["weld_distance"])
    results: list[ModelResult] = []
    for rel in rels:
        path = root / rel
        try:
            before = sha256_file(path)
        except OSError:
            results.append(ModelResult(rel, "0" * 64, "unknown", (), "cannot read the model"))
            continue
        shots = renders_dir / rel.replace("/", "__") if renders_dir is not None else None
        measurement, reason = measure_model(blender, path, timeout, shots, weld, runner)
        if measurement is not None and sha256_file(path) != before:
            measurement, reason = None, "input file changed during measurement"
        checks: tuple[Check, ...] = ()
        version = "unknown"
        if measurement is not None:
            try:
                checks = tuple(evaluate(measurement, limits.data, rel))
                version = str(measurement.get("blender_version", "unknown"))[:40]
            except MeasurementError as exc:
                reason = f"invalid measurement: {exc}"
        results.append(ModelResult(rel, before, version, checks, reason))
    return results
