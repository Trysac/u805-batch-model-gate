# batch-model-gate

> **Level: L2.** Tested on 2027-01-01 with Blender 5.2.3, on Windows. The models were made with Blender 4.5. CI does not run the engine. Cases, results and limits: [evidence/2027-01-01](evidence/2027-01-01/README.md).

Batch gate that measures FBX, GLB and OBJ models with Blender against a limits file, before they are imported into a game engine.

AI-generated 3D models often arrive with wrong scale, pivot, orientation or polygon counts. Checking them by hand does not scale. This tool accepts or rejects a whole folder of models and writes a machine-readable report (contract `tool-report.v1`).

## Install

```
pip install git+https://github.com/Trysac/u805-batch-model-gate
```

Blender must be installed separately; pass its executable with `--blender` or set `BLENDER_EXE`. The console script is not installed; run the tool as `python -m batch_model_gate`.

## Usage

```python
from pathlib import Path
from batch_model_gate import check_models, build_report, load_limits
from batch_model_gate.batch import discover

root = Path("models").resolve()
limits = load_limits("limites.json")
results = check_models(root, discover(root), limits, "/path/to/blender")
print(build_report(results, limits.sha256, "2025-01-02T03:04:05Z")["verdict"])
```

Command line:

```
python -m batch_model_gate check models --limits limites.json --out out/ --renders
```

The run writes `out/report.json`, `out/results.csv` with the header `file,sha256,part,check,value,limit,result,blender_version,run_at`, and with `--renders` six PNG views per model under `out/renders/`.

Exit codes: 0 pass, 1 a model failed a rule, 2 a model could not be measured, 4 tool error.

## Public API

- `discover(root)`: model files (`.fbx`, `.glb`, `.gltf`, `.obj`) sorted by relative POSIX path. Raises `BatchError` above 10000 models.
- `load_limits(path)`: reads and validates a limits file (at most 1 MiB). Returns `Limits` with `data` and `sha256`. Raises `LimitsError`.
- `measure_model(blender, model, timeout_s, renders_dir=None, weld=0.0001, runner=...)`: runs one Blender process and returns `(measurement, None)` or `(None, reason)`.
- `check_models(root, files, limits, blender, renders_dir=None, runner=...)`: measures and evaluates every model; one failure never stops the batch. Returns a list of `ModelResult`.
- `evaluate(measurement, limits, rel)`: applies the rules to one raw measurement and returns `Check` objects. Raises `MeasurementError` for a missing key or wrong type.
- `build_report(results, config_sha256, date)`, `validate_report(report)`: build and check the `tool-report.v1` object. `validate_report` raises `ReportError`.
- Errors: `ModelGateError` (base, with a `code`), `BatchError`, `LimitsError`, `MeasurementError`, `ReportError`.

Limits in `limites.json` include `timeout_s`, `max_triangles` (with `default` and per-level values), `scale_reference`, `up_axis`, `max_islands`, `pivot_tolerance_m`, `weld_distance`, `open_edges_allowed`, `models`. Unknown keys are rejected.

Each entry of `models` is a file path relative to the checked folder and accepts:

- `class`: a name that `open_edges_allowed` can list.
- `static`: `true` skips the skeleton rules.
- `movable`: names of parts whose pivot is a hinge, on the edge of the part.
- `pivot`: `base-centre` (default) or `base-corner`, for modules that snap to a grid.
- `pivot_tolerance_m`, `max_islands`: replace the general value for that model only, for example a wall made of eleven stones.

Rules: `max-triangles`, `scale-reference`, `pivot-outside-base`, `orientation-axis`, `empty-material-slot`, `missing-texture`, `normals-inverted`, `zero-area-faces`, `open-edges`, `loose-vertices`, `parts-joined`, `weight-missing`, `bone-unused`. A failed rule is an `error` finding. Collision parts, named `UCX_*`, `UBX_*`, `USP_*`, `UCP_*` or `COL_*`, are excluded from every count and check.

Security model: see [docs/SECURITY.md](docs/SECURITY.md).

## Status

The rules, limits, report and batch logic are covered by tests using dict fixtures and a fake Blender executable generated at test time. The real Blender measurement was run with Blender 5.2.3 on generated GLB, FBX and OBJ models: the sound ones pass and each of the 13 rules is triggered by one deliberate defect and no other. That test runs only when `BLENDER_EXE` is set; otherwise it is skipped and the output says so.

## Development

```
uv sync
uv run python scripts/check.py
```
