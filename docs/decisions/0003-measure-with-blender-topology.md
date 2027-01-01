# Measure with Blender topology and test against real models

Status: accepted

## Context

The first measurement script passed every unit test and crashed on every real model, because the tests used a fake Blender. Its inverted-normal heuristic compared each face with the direction to the centre of the part, which marks correct faces of concave models as inverted.

## Decision

Faces are compared with their neighbours through the shared edges, and a closed surface is checked with its signed volume. The orientation is the axis that the authored up direction ends on. Collision names follow the Unreal prefixes plus `COL_`. The conformance test builds sound models and one model per rule inside Blender, and requires that each breaks its own rule and no other.

The contract file `tool-report.v1` is copied byte for byte. Its SHA-256 is `f02112787ac614e62a795cd60e159a6399c6a4866e74eb1d4458455fc00cd3a2`, and a test fails if the copy changes.

## Consequences

Any change to the script must be run with `BLENDER_EXE` set; CI has no Blender and says so by skipping. An open surface that is wholly reversed is still not detected.
