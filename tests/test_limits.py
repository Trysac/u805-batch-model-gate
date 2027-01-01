from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from batch_model_gate.errors import LimitsError
from batch_model_gate.limits import MAX_BYTES, load_limits, parse_limits

BASE: dict[str, Any] = {"max_triangles": {"default": 100}}


def raw(**extra: Any) -> bytes:
    return json.dumps({**BASE, **extra}).encode()


def test_defaults_and_sha() -> None:
    data = raw()
    lim = parse_limits(data)
    assert lim.data["timeout_s"] == 60
    assert lim.data["weld_distance"] == 0.0001
    assert lim.data["up_axis"] == "Z"
    assert lim.data["max_islands"] == 1
    assert lim.data["models"] == {}
    assert lim.sha256 == hashlib.sha256(data).hexdigest()


def test_full_file_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "limites.json"
    path.write_bytes(
        raw(
            timeout_s=10,
            up_axis="Y",
            open_edges_allowed=["vegetation"],
            scale_reference={"min_m": 0.1},
            models={"a.glb": {"class": "vegetation", "static": True, "movable": ["x"]}},
        )
    )
    lim = load_limits(path)
    assert lim.data["timeout_s"] == 10
    assert lim.data["scale_reference"]["min_m"] == 0.1
    assert lim.data["models"]["a.glb"]["static"] is True


BAD = [
    b"{",
    b"\xff",
    b"[]",
    b"{}",
    raw(surprise=1),
    raw(timeout_s=0),
    raw(timeout_s=99999),
    raw(timeout_s=True),
    raw(timeout_s="x"),
    raw(up_axis="Q"),
    raw(max_islands=0),
    raw(open_edges_allowed="a"),
    raw(open_edges_allowed=[1]),
    raw(scale_reference={"min_m": 5, "max_m": 1}),
    raw(scale_reference={"other": 1}),
    raw(models=[]),
    raw(models={"a": 1}),
    raw(models={"a": {"bogus": 1}}),
    raw(models={"a": {"class": 1}}),
    raw(models={"a": {"static": "yes"}}),
    raw(models={"a": {"movable": "x"}}),
    json.dumps({"max_triangles": {}}).encode(),
    json.dumps({"max_triangles": {"default": 0}}).encode(),
    json.dumps({"max_triangles": {"default": 1.5}}).encode(),
    b'{"max_triangles": {"default": 1}, "pivot_tolerance_m": NaN}',
]


@pytest.mark.parametrize("data", BAD)
def test_invalid_limits_raise(data: bytes) -> None:
    with pytest.raises(LimitsError):
        parse_limits(data)


def test_deeply_nested_json_is_rejected() -> None:
    with pytest.raises(LimitsError):
        parse_limits(b"[" * 100000)


def test_oversized_input_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(LimitsError, match="larger"):
        parse_limits(b" " * (MAX_BYTES + 1))
    big = tmp_path / "big.json"
    big.write_bytes(b" " * (MAX_BYTES + 1))
    with pytest.raises(LimitsError, match="larger"):
        load_limits(big)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(LimitsError, match="cannot read"):
        load_limits(tmp_path / "nope.json")


def test_long_key_is_truncated_in_message() -> None:
    with pytest.raises(LimitsError) as info:
        parse_limits(raw(**{"k" * 500: 1}))
    assert len(str(info.value)) <= 200
    assert info.value.code == "limits-error"
