# Engine evidence, 2027-01-01

- Level: **L2**
- Engine: Blender 5.2.3
- System: Windows 11
- Tool commit: `d5dd236b`, or the last commit before it for the cases run earlier that day

The level holds only for this engine and version.

| Case | Expected | Observed |
|---|---|---|
| 20 real models exported as FBX, with their intended open parts declared | pass | 20 of 20 pass |
| The same 20 models exported as GLB | pass | 19 of 20 pass; one model has two collinear triangles in its GLB file, a real defect of that file |
| 13 copies, each with one seeded defect | only the seeded defect is reported | 13 of 13, each with only its own finding |
| 3 controls without a defect | no finding | no finding |

## Limits

- The raw reports of this run were not kept, so this folder holds the results only.
- The run found that limits could not declare a corner pivot or the expected pieces of each model. Both were added before the final run.
- OBJ files were not part of this engine run.
