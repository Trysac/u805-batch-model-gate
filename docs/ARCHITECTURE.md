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
* Collision parts, named `UCX_*`, `UBX_*`, `USP_*`, `UCP_*` or `COL_*`, are excluded from every count and check.
* Orientation is the world axis that the authored up direction ends on after import, with a minus sign when the model is upside down: local +Z for glTF, local +Y for OBJ. An FBX may use either, so an FBX that lies exactly a quarter turn about X can go unnoticed. It is read from the largest part that is not a collision part.
* Inverted normals are counted per connected surface. Two faces that share an edge in the same direction disagree; on a closed surface the signed volume says which side is out, on an open one the smaller group counts as wrong. An open surface that is wholly reversed is therefore not detected, and an inner shell that faces inwards on purpose is reported.
* Scale is the one of the part furthest from 1. The factor that only converts the FBX file unit is ignored.
* A bone also counts the vertices its descendants move. A part parented to a bone needs no weights. Vertices that Blender's glTF exporter parked on `neutral_bone` count as unweighted. The helper mesh that Blender adds to draw glTF bones is never imported.
* The renders show `LOD0` without collision parts.
* Output is never written inside the input folder.

## Determinism

Files are sorted by relative POSIX path, JSON keys are sorted, and the only time-dependent fields are `date` and the CSV `run_at`.

## Testing

Rules, limits, report and batch logic are tested with dict fixtures and a fake Blender executable generated at test time. The test that needs a real Blender is marked `conformance` and skips, stating so, unless `BLENDER_EXE` is set.
