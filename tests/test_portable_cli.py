from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from support import LIMITS_FILE, good, make

from batch_model_gate import cli
from batch_model_gate.batch import check_models as real_check


def fake_runner(bad: set[str], slow: set[str]) -> Any:
    def runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        name = Path(cmd[cmd.index("--") + 1]).name
        if name in slow:
            raise subprocess.TimeoutExpired(cmd, 1)
        m = make("open-edges") if name in bad else good()
        out = b"noise\nMODEL_GATE_JSON:" + json.dumps(m).encode() + b"\n"
        return subprocess.CompletedProcess(cmd, 0, out, b"")

    return runner


def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: set[str], slow: set[str], *extra: str
) -> tuple[int, Path]:
    folder = tmp_path / "in"
    (folder / "sub").mkdir(parents=True)
    for n in ("a.glb", "b.fbx", "sub/c.obj"):
        (folder / n).write_bytes(b"x" + n.encode())
    (folder / "notes.txt").write_text("x")
    limits = tmp_path / "limites.json"
    limits.write_text(json.dumps(LIMITS_FILE))
    runner = fake_runner(bad, slow)

    def patched(*args: Any, **kwargs: Any) -> Any:
        return real_check(*args, runner=runner, **kwargs)

    monkeypatch.setattr(cli, "check_models", patched)
    out = tmp_path / "salida"
    argv = ["check", str(folder), "--limits", str(limits), "--out", str(out), "--blender", "bl"]
    code = cli.main([*argv, *extra], stdout=io.StringIO())
    return code, out


def test_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, out = run(tmp_path, monkeypatch, set(), set())
    assert code == 0
    report = json.loads((out / "report.json").read_text())
    assert report["verdict"] == "pass"
    assert len(report["inputs"]) == 3


def test_fail_and_not_measured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, out = run(tmp_path, monkeypatch, {"a.glb"}, {"b.fbx"}, "--renders")
    assert code == 1
    assert "not_measured" in (out / "results.csv").read_text()


def test_only_not_measured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, _ = run(tmp_path, monkeypatch, set(), {"b.fbx"})
    assert code == 2


def test_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BLENDER_EXE", raising=False)
    limits = tmp_path / "l.json"
    limits.write_text(json.dumps(LIMITS_FILE))
    folder = tmp_path / "f"
    folder.mkdir()
    base = ["check", str(folder), "--limits", str(limits)]
    assert cli.main([*base, "--out", str(tmp_path / "o")]) == 4
    assert cli.main([*base, "--out", str(folder / "o"), "--blender", "b"]) == 4
    assert cli.main([*base, "--out", str(tmp_path / "o"), "--blender", "b"]) == 4
    assert cli.main(["check", str(tmp_path / "no"), "--limits", str(limits), "--out", "x"]) == 4
