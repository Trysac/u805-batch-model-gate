# Security notes

## Threat model

`trysac-batch-model-gate` reads a limits file, reads model files and runs the Blender executable as a subprocess. It has no network access and no runtime dependencies.

Defended:

- **Shell injection**: Blender is started with an argument list and `subprocess.run`, never through a shell.
- **Oversized input**: the limits file is capped at 1 MiB; the model folder at 10000 models; Blender's standard output at 8 MiB; each Blender process at `timeout_s`.
- **Malformed measurements**: the rules core raises `MeasurementError` for missing keys or wrong types; the measurement is parsed as JSON and must be a JSON object.
- **Input mutation**: input files are only read; the sha256 is compared before and after measuring, and a changed file is reported as not measured.
- **Path escape**: files resolved outside the checked folder are rejected; the output folder must lie outside the models folder; symbolic links are skipped during discovery.
- **Unknown limits keys**: rejected with `LimitsError`.

Not defended:

- The Blender executable and the Blender process are trusted; the tool does not sandbox a malicious model that exploits Blender's importers.
- A model can still exhaust memory or disk inside Blender before `timeout_s` expires.
- Report and CSV files are written without file locking; concurrent runs to the same output folder are not protected.
- The tool does not verify the integrity of the Blender binary.

## Publishing

Releases are published to PyPI with trusted publishing (OIDC) when available, never with a long-lived token stored in the repository.

To report a vulnerability, see [SECURITY.md](../SECURITY.md).
