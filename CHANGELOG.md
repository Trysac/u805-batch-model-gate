# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The Blender script crashed on every real model; it now measures GLB, FBX and OBJ with Blender 5.2.3.
- Measure inverted normals per connected surface instead of by the direction to the centre, which rejected concave models.
- Count a bone's descendants, skip glTF helper meshes and report vertices parked on `neutral_bone` as unweighted.
- Ignore the FBX file-unit factor in the scale check and report an upside-down axis.
- Ship the original `tool-report.v1` contract file instead of a rewritten one.

### Added

- Add the results of the engine run of 2027-01-01 in `evidence/`, and state the tested level and engine in the README.
- A model can declare `pivot`, `pivot_tolerance_m` and `max_islands` of its own in the limits file.
- Exclude `UBX_*`, `USP_*`, `UCP_*` and `COL_*` collision parts as well as `UCX_*`.
- Add a real-Blender test with sound models and one defect per rule.

- Add batch-model-gate: Blender-backed batch gate with a pure rules core, limites.json limits, C5 tool-report.v1 report, CSV, renders and a CLI.
- Initial project structure from the factory utility template.
