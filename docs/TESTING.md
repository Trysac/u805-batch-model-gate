# Testing

## Running

```sh
uv run pytest --cov=batch_model_gate   # tests with coverage report
uv run python scripts/check.py      # every gate, as CI runs it
```

## Policy

- Branch coverage of `src/batch_model_gate` must stay at or above 85 %.
- Tests exercise the public API (`import batch_model_gate`) and assert return values, raised exceptions and their messages.
- Tests are deterministic: no network, no wall clock, no dependence on test order.

## Test files

- `tests/test_rules.py`: the pure rules core over dict measurements.
- `tests/test_limits.py`: validation of `limites.json`, defaults and error messages.
- `tests/test_report.py`: report building, schema validation and CSV output.
- `tests/test_batch_model_gate.py`: discovery, command construction, Blender output parsing, and batch behaviour with a fake Blender executable generated at test time.
- `tests/test_batch_cli.py`: the command line, exit codes and output files.
- `tests/test_blender_real.py`: conformance test marked `conformance`; it runs the real measurement script only when `BLENDER_EXE` is set and skips otherwise, stating so.
- `tests/make_fixtures.py` and `tests/support.py`: shared helpers for fixtures.

`blender/measure.py` is excluded from coverage and is exercised only by the conformance test.
