"""Batch gate that measures FBX, GLB and OBJ models with Blender against a limits file."""

from batch_model_gate.batch import check_models, measure_model
from batch_model_gate.core.rules import Check, evaluate
from batch_model_gate.errors import (
    BatchError,
    LimitsError,
    MeasurementError,
    ModelGateError,
    ReportError,
)
from batch_model_gate.limits import Limits, load_limits
from batch_model_gate.report import ModelResult, build_report, validate_report
from batch_model_gate.version import __version__

__all__ = [
    "BatchError",
    "Check",
    "Limits",
    "LimitsError",
    "MeasurementError",
    "ModelGateError",
    "ModelResult",
    "ReportError",
    "__version__",
    "build_report",
    "check_models",
    "evaluate",
    "load_limits",
    "measure_model",
    "validate_report",
]
