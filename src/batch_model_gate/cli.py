"""Command line: ``model-gate check FOLDER --limits FILE --out DIR``."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from batch_model_gate.batch import check_models, discover
from batch_model_gate.errors import BatchError, ModelGateError
from batch_model_gate.limits import load_limits
from batch_model_gate.report import build_report, csv_text, to_json, validate_report

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_NOT_MEASURED = 2
EXIT_ERROR = 4


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="model-gate", description="Gate 3D models against a limits file using Blender."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="measure every model in a folder")
    check.add_argument("folder")
    check.add_argument("--limits", required=True)
    check.add_argument("--out", required=True)
    check.add_argument("--renders", action="store_true")
    check.add_argument("--blender", default=None)
    return parser


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _run(ns: argparse.Namespace, clock: Callable[[], datetime], out: TextIO) -> int:
    limits = load_limits(ns.limits)
    folder = Path(ns.folder).resolve()
    if not folder.is_dir():
        raise BatchError("the models folder does not exist")
    outdir = Path(ns.out).resolve()
    if outdir == folder or folder in outdir.parents:
        raise BatchError("the output folder must be outside the models folder")
    blender = ns.blender or os.environ.get("BLENDER_EXE")
    if not blender:
        raise BatchError("no Blender executable: pass --blender or set BLENDER_EXE")
    files = discover(folder)
    if not files:
        raise BatchError("no FBX, GLB or OBJ models found")
    renders = outdir / "renders" if ns.renders else None
    now = clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    results = check_models(folder, files, limits, blender, renders)
    report = build_report(results, limits.sha256, now)
    validate_report(report)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "report.json").write_text(to_json(report), encoding="utf-8")
    (outdir / "results.csv").write_text(csv_text(results, now), encoding="utf-8", newline="")
    print(f"verdict: {report['verdict']} - {report['summary']}", file=out)
    if report["verdict"] == "fail":
        return EXIT_FAIL
    return EXIT_NOT_MEASURED if report["verdict"] == "not_measured" else EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], datetime] | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run the command line and return the exit code.

    0 pass, 1 a model failed a rule, 2 some model was not measured, 4 tool error.
    """
    ns = build_parser().parse_args(argv)
    try:
        return _run(ns, clock or _utc_now, stdout or sys.stdout)
    except ModelGateError as exc:
        print(f"error[{exc.code}]: {exc}", file=sys.stderr)
        return EXIT_ERROR
