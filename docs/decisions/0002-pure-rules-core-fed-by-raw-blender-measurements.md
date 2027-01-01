# Pure rules core fed by raw Blender measurements

Status: accepted (generated, pending human review)

## Context

Models must be checked against many limits, but Blender is slow, can crash and cannot be used in unit tests. A crashing script and a rejected model must also be told apart.

## Decision

Blender only measures: one separate process per model prints raw JSON. All rules live in a pure core that works on dicts, never imports bpy and raises MeasurementError on malformed input. The batch runner applies a timeout, treats timeouts, exit code 3 and invalid output as not_measured, and verifies the input sha256 before and after. Reports follow C5 tool-report.v1 and are validated against a shipped schema with a small built-in validator, so no dependency is needed.

## Consequences

Rules are fully testable with dict fixtures and a fake Blender executable; property tests on translation and file order are cheap. The real Blender script is only covered by an opt-in conformance test, so its measurements (orientation and inverted-normal heuristics) are the least verified part.
