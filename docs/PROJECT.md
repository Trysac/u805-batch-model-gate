# Project record

## Objective

Batch gate that measures FBX, GLB and OBJ models with Blender against a limits file, before they are imported into a game engine. AI-generated models often arrive with wrong scale, pivot, orientation or polygon counts; a batch must be accepted or rejected before import.

## Scope

- In scope: checking a folder of FBX, GLB, GLTF and OBJ models with Blender against limits in `limites.json`; triangle counts per level of detail; size, scale, pivot, orientation; materials and textures; mesh integrity (normals, zero-area faces, open edges, loose vertices, islands); joined parts; skinning weights and unused bones; a JSON report (`tool-report.v1`), a CSV and optional renders.
- Out of scope: fixing models, judging aesthetics.

## Timeline

| Date | Event                                                 |
| ---- | ----------------------------------------------------- |
| 2026 | Repository created from the factory utility template. |

## Effort metrics

Measured values only; a value that has not been measured stays "pending measurement".

| Metric                  | Value               |
| ----------------------- | ------------------- |
| Tokens (input / output) | 483288 / 93607      |
| Hours (human)           | pending measurement |
| Cost (USD)              | 0.7323              |
