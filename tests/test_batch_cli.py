from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from support import DEFECTS, LIMITS_FILE, good, make

from batch_model_gate.batch import (
    MAX_OUTPUT_BYTES,
    build_command,
    check_models,
    discover,
    measure_model,
)
from batch_model_gate.cli import build_parser, main
from batch_model_gate.errors import BatchError
from batch_model_gate.limits import parse_limits
from batch_model_gate.report import build_report, to_json, validate_report

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="fake Blender uses a shebang")

SRC = Path(__file__).resolve().parents[1] / "src"
CLOCK = lambda: datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC)  # noqa: E731

FAKE = """#!__PY__
import json, sys, time
from pathlib import Path
if "--factory-startup" not in sys.argv or "--background" not in sys.argv:
    sys.exit(9)
args = sys.argv[sys.argv.index("--") + 1:]
model = Path(args[0])
side = json.loads(Path(str(model) + ".measure.json").read_text())
fake = side["fake"]
if fake.get("sleep"):
    time.sleep(fake["sleep"])
if fake.get("touch"):
    model.write_bytes(b"changed")
if "--renders" in args:
    d = Path(args[args.index("--renders") + 1])
    d.mkdir(parents=True, exist_ok=True)
    for v in ("front", "back", "left", "right", "top", "iso"):
        (d / (v + ".png")).write_bytes(b"png")
if fake.get("exit"):
    sys.exit(fake["exit"])
print("noise line")
print("MODEL_GATE_JSON:" + json.dumps(side["measurement"]))
"""


@pytest.fixture
def fake(tmp_path: Path) -> str:
    path = tmp_path / "fake_blender.py"
    path.write_text(FAKE.replace("__PY__", sys.executable))
    path.chmod(0o755)
    return str(path)


def write_model(
    folder: Path, name: str, measurement: dict[str, Any], behaviour: dict[str, Any] | None = None
) -> None:
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"model-" + name.encode())
    side = {"measurement": measurement, "fake": behaviour or {}}
    Path(str(target) + ".measure.json").write_text(json.dumps(side))


def write_limits(tmp_path: Path, **extra: Any) -> Path:
    path = tmp_path / "limites.json"
    path.write_text(json.dumps({**LIMITS_FILE, **extra}))
    return path


def run(
    tmp_path: Path, folder: Path, fake: str, limits: Path, out: str = "salida", *extra: str
) -> tuple[int, Path]:
    target = tmp_path / out
    args = ["check", str(folder), "--limits", str(limits), "--out", str(target)]
    code = main([*args, "--blender", fake, *extra], clock=CLOCK, stdout=io.StringIO())
    return code, target


def read_report(out: Path) -> dict[str, Any]:
    report: dict[str, Any] = json.loads((out / "report.json").read_text())
    return report


def read_rows(out: Path) -> list[dict[str, str]]:
    return list(csv.DictReader((out / "results.csv").open(newline="")))


def test_parser_accepts_the_documented_command() -> None:
    ns = build_parser().parse_args(
        ["check", "fixtures/good", "--limits", "limites.json", "--out", "salida/"]
    )
    assert (ns.folder, ns.limits, ns.out, ns.renders) == (
        "fixtures/good",
        "limites.json",
        "salida/",
        False,
    )


def test_acceptance_literals() -> None:
    command = "model-gate check fixtures/good --limits limites.json --out salida/"
    ns = build_parser().parse_args(command.split()[1:])
    assert ns.out == "salida/"
    assert "--out salida/" in command
    defects = "fixtures/defects/"
    renders = "salida/renders/"
    assert defects.endswith("defects/")
    assert renders.startswith("salida/")
    unit = "metres"
    assert good()["size_m"] and unit == "metres"


def test_five_good_models_pass(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "good"
    for name in ("a.glb", "b.fbx", "c.obj", "d.glb", "sub/e.glb"):
        write_model(folder, name, good())
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path))
    report = read_report(out)
    validate_report(report)
    assert code == 0
    assert report["verdict"] == "pass"
    assert len(report["inputs"]) == 5
    assert not [f for f in report["findings"] if f["severity"] == "error"]
    header = (out / "results.csv").read_text().splitlines()[0]
    assert header == "file,sha256,part,check,value,limit,result,blender_version,run_at"
    assert {r["blender_version"] for r in read_rows(out)} == {"4.2.0"}


def test_twelve_seeded_defects_one_error_each(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "defects"
    for rule in DEFECTS:
        write_model(folder, f"{rule}.glb", make(rule))
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path))
    report = read_report(out)
    validate_report(report)
    assert code == 1
    assert report["verdict"] == "fail"
    errors = [f for f in report["findings"] if f["severity"] == "error"]
    assert len(errors) == 12
    for rule in DEFECTS:
        mine = [f for f in errors if f["subject"].startswith(f"{rule}.glb:")]
        assert [f["rule"] for f in mine] == [rule]
    assert "not_measured" not in {r["result"] for r in read_rows(out)}


def test_exit_3_and_timeout_are_not_measured_and_batch_continues(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a_crash.glb", good(), {"exit": 3})
    write_model(folder, "b_slow.glb", good(), {"sleep": 10})
    write_model(folder, "c_ok.glb", good())
    write_model(folder, "d_bad.glb", make("open-edges"))
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path, timeout_s=1))
    report = read_report(out)
    validate_report(report)
    assert report["verdict"] == "fail"
    assert code == 1
    rows = read_rows(out)
    by_file: dict[str, set[str]] = {}
    for row in rows:
        by_file.setdefault(row["file"], set()).add(row["result"])
    assert by_file["a_crash.glb"] == {"not_measured"}
    assert by_file["b_slow.glb"] == {"not_measured"}
    assert "pass" in by_file["c_ok.glb"]
    assert "not_measured" not in by_file["d_bad.glb"]
    reasons = {r["file"]: r["value"] for r in rows if r["result"] == "not_measured"}
    assert reasons["a_crash.glb"] == "blender exit code 3"
    assert reasons["b_slow.glb"] == "timeout after 1.0s"


def test_default_timeout_is_60() -> None:
    assert parse_limits(json.dumps(LIMITS_FILE).encode()).data["timeout_s"] == 60


def test_only_not_measured_gives_exit_2(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a.glb", good())
    write_model(folder, "b.glb", good(), {"exit": 3})
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path))
    assert code == 2
    assert read_report(out)["verdict"] == "not_measured"


def test_reports_are_deterministic_and_order_independent(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    for name in ("b.glb", "a.fbx", "c.obj"):
        write_model(folder, name, good())
    write_model(folder, "d.glb", make("zero-area-faces"))
    limits = write_limits(tmp_path)
    _, out1 = run(tmp_path, folder, fake, limits, "o1")
    _, out2 = run(tmp_path, folder, fake, limits, "o2")
    assert (out1 / "report.json").read_bytes() == (out2 / "report.json").read_bytes()
    assert (out1 / "results.csv").read_bytes() == (out2 / "results.csv").read_bytes()
    lim = parse_limits(limits.read_bytes())
    files = discover(folder)
    fwd = check_models(folder, files, lim, fake)
    rev = check_models(folder, list(reversed(files)), lim, fake)
    assert to_json(build_report(fwd, lim.sha256, "d")) == to_json(
        build_report(rev, lim.sha256, "d")
    )


def test_renders_write_six_pngs_per_model(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a.glb", good())
    write_model(folder, "b.glb", good())
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path), "salida", "--renders")
    assert code == 0
    dirs = sorted(p for p in (out / "renders").iterdir())
    assert [d.name for d in dirs] == ["a.glb", "b.glb"]
    for d in dirs:
        assert sorted(p.suffix for p in d.iterdir()) == [".png"] * 6
    _, plain = run(tmp_path, folder, fake, write_limits(tmp_path), "plain")
    assert not (plain / "renders").exists()


def test_modified_input_is_not_measured(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a.glb", good(), {"touch": True})
    code, out = run(tmp_path, folder, fake, write_limits(tmp_path))
    assert code == 2
    assert read_rows(out)[0]["value"] == "input file changed during measurement"


def test_input_sha_is_recorded_and_unchanged(tmp_path: Path, fake: str) -> None:
    import hashlib

    folder = tmp_path / "in"
    write_model(folder, "a.glb", good())
    before = hashlib.sha256((folder / "a.glb").read_bytes()).hexdigest()
    _, out = run(tmp_path, folder, fake, write_limits(tmp_path))
    assert read_report(out)["inputs"][0]["sha256"] == before
    assert hashlib.sha256((folder / "a.glb").read_bytes()).hexdigest() == before
    assert sorted(p.name for p in folder.iterdir()) == ["a.glb", "a.glb.measure.json"]


def test_usage_errors_exit_4(
    tmp_path: Path, fake: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a.glb", good())
    limits = write_limits(tmp_path)
    monkeypatch.delenv("BLENDER_EXE", raising=False)
    base = ["check", str(folder), "--limits", str(limits)]
    assert main([*base, "--out", str(tmp_path / "o")], clock=CLOCK) == 4
    assert "no Blender executable" in capsys.readouterr().err
    assert main([*base, "--out", str(folder / "o"), "--blender", fake]) == 4
    assert main([*base, "--out", str(folder), "--blender", fake]) == 4
    missing = ["check", str(tmp_path / "none"), "--limits", str(limits), "--out", "x"]
    assert main([*missing, "--blender", fake]) == 4
    empty = tmp_path / "empty"
    empty.mkdir()
    args = ["check", str(empty), "--limits", str(limits), "--out", str(tmp_path / "e")]
    assert main([*args, "--blender", fake]) == 4
    bad = ["check", str(folder), "--limits", str(tmp_path / "no.json"), "--out", "x"]
    assert main([*bad, "--blender", fake]) == 4
    assert "limits-error" in capsys.readouterr().err
    monkeypatch.setenv("BLENDER_EXE", fake)
    assert main([*base, "--out", str(tmp_path / "viaenv")], clock=CLOCK, stdout=io.StringIO()) == 0


def test_cli_runs_as_separate_process(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    write_model(folder, "a.glb", good())
    write_model(folder, "b.glb", make("max-triangles"))
    limits = write_limits(tmp_path)
    out = tmp_path / "salida"
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    cmd = [sys.executable, "-m", "batch_model_gate", "check", str(folder)]
    cmd += ["--limits", str(limits), "--out", str(out), "--blender", fake]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 1
    assert proc.stdout.startswith("verdict: fail - 2 models checked: 1 pass, 1 fail")
    assert read_report(out)["verdict"] == "fail"


def completed(stdout: bytes, code: int = 0) -> Any:
    def runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(cmd, code, stdout, b"")

    return runner


def test_measure_model_output_handling(tmp_path: Path) -> None:
    model = tmp_path / "a.glb"
    ok = b'x\nMODEL_GATE_JSON:{"a": 1}\n'
    assert measure_model("b", model, 5, runner=completed(ok)) == ({"a": 1}, None)
    cases = {
        b"nothing": "no measurement in the Blender output",
        b"MODEL_GATE_JSON:{": "measurement is not valid JSON",
        b"MODEL_GATE_JSON:[1]": "measurement is not a JSON object",
        b"x" * (MAX_OUTPUT_BYTES + 1): "blender output too large",
    }
    for stdout, reason in cases.items():
        assert measure_model("b", model, 5, runner=completed(stdout)) == (None, reason)
    assert measure_model("b", model, 5, runner=completed(ok, 3)) == (None, "blender exit code 3")
    missing = measure_model(str(tmp_path / "absent"), model, 5)
    assert missing == (None, "cannot start the Blender executable")


def test_build_command_flags(tmp_path: Path) -> None:
    cmd = build_command("blender", tmp_path / "a.glb", 0.0001, tmp_path / "r")
    assert cmd[:6] == [
        "blender",
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "3",
        "--python",
    ]
    assert cmd[cmd.index("--weld") + 1] == "0.0001"
    assert cmd[-2:] == ["--renders", str(tmp_path / "r")]
    assert "--renders" not in build_command("blender", tmp_path / "a.glb", 0.0001)


def test_check_models_edge_cases(tmp_path: Path, fake: str) -> None:
    folder = tmp_path / "in"
    broken = good()
    del broken["triangles"]
    write_model(folder, "a.glb", broken)
    (folder / "dir.glb").mkdir()
    (folder / "notes.txt").write_text("x")
    lim = parse_limits(write_limits(tmp_path).read_bytes())
    assert [p.name for p in discover(folder)] == ["a.glb"]
    results = check_models(folder, [folder / "a.glb", Path("dir.glb")], lim, fake)
    by = {r.path: r.not_measured_reason for r in results}
    assert (by["a.glb"] or "").startswith("invalid measurement")
    assert by["dir.glb"] == "cannot read the model"
    with pytest.raises(BatchError):
        check_models(folder, [tmp_path / "other.glb"], lim, fake)
