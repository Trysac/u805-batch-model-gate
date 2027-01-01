"""Typed errors with stable machine-readable codes."""

from __future__ import annotations


class ModelGateError(Exception):
    """Base error of the library; messages are capped at 200 characters."""

    code = "model-gate-error"

    def __init__(self, message: str) -> None:
        super().__init__(message[:200])


class MeasurementError(ModelGateError):
    """A raw measurement is malformed or lacks a required key."""

    code = "measurement-error"


class LimitsError(ModelGateError):
    """The limits file is unreadable or invalid."""

    code = "limits-error"


class ReportError(ModelGateError):
    """A report does not conform to the tool-report.v1 schema."""

    code = "report-error"


class BatchError(ModelGateError):
    """The batch cannot run (bad folder, missing Blender, unsafe output)."""

    code = "batch-error"
