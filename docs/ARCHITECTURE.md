# Architecture

`batch-model-gate` checks a folder of FBX, GLB and OBJ models with Blender, applies the limits of a `limites.json` file and emits a report that follows contract `tool-report.v1`.

## Layers

| Layer | Module | Rule |
|---|---|---|
| Pure rules | `batch_model_gate.core.rules` | Works on plain dicts. Never imports `bpy`. Raises `MeasurementError` for a missing or malformed key. |
| Limits | `batch_model_gate.limits` | Validates `limites.json` (1 MiB cap) and applies defaults. |
| Measurement | `batch_model_gate.blender.measure` | The only file that imports `bpy`. One Blender process per model; measures only and prints one `MODEL_GATE_JSON:` line. |
| Batch | `batch_model_gate.batch` | Starts Blender with `--background --factory-startup --python-exit-code 3`, applies `timeout_s`, compares the input sha256 before and after measuring. |
| Report | `batch_model_gate.report` | Builds `report.json`, validates it against the bundled schema `schemas/c5-tool-report.v1.schema.json`, writes the CSV. |
| CLI | `batch_model_gate.cli` | `python -m batch_model_gate check FOLDER --limits FILE --out DIR [--renders] [--blender EXE]`. |

## Verdicts and exit codes

A rule fails through a finding with severity `error`. The run verdict is `fail` when any error exists, otherwise `not_measured` when any model could not be measured, otherwise `pass`. Exit codes: 0 pass, 1 fail, 2 not measured, 4 tool error. Blender exits 0 for a model that merely breaks a rule; `--python-exit-code` only covers a crashing script.

## Measurement conventions

* Duplicate vertices are welded by distance `weld_distance` (default 0.0001) in a bmesh copy; the file is never modified and its sha256 is compared afterwards.
* Parts named `UCX_*` are excluded from every count and check.
* Orientation is the world axis that the root object's local +Z maps to. Inverted normals are detected through a negative signed volume relative to the centre of a mesh.
* Output is never written inside the input folder.

## Determinism

Files are sorted by relative POSIX path, JSON keys are sorted, and the only time-dependent fields are `date` and the CSV `run_at`.

## Testing

Rules, limits, report and batch logic are tested with dict fixtures and a fake Blender executable generated at test time. The test that needs a real Blender is marked `conformance` and skips, stating so, unless `BLENDER_EXE` is set.
