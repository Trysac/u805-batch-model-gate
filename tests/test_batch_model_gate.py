import batch_model_gate
from batch_model_gate import ModelGateError


def test_version_and_exports() -> None:
    assert batch_model_gate.__version__ == "0.1.0"
    for name in batch_model_gate.__all__:
        assert hasattr(batch_model_gate, name)


def test_error_hierarchy_and_codes() -> None:
    codes = {
        batch_model_gate.MeasurementError: "measurement-error",
        batch_model_gate.LimitsError: "limits-error",
        batch_model_gate.ReportError: "report-error",
        batch_model_gate.BatchError: "batch-error",
    }
    for cls, code in codes.items():
        assert issubclass(cls, ModelGateError)
        assert cls.code == code
    assert len(str(ModelGateError("x" * 500))) == 200
