"""Generates fixture models (no binaries are committed)."""

from __future__ import annotations

from pathlib import Path

CUBE = """o Cube
v -0.5 -0.5 0
v 0.5 -0.5 0
v 0.5 0.5 0
v -0.5 0.5 0
v -0.5 -0.5 1
v 0.5 -0.5 1
v 0.5 0.5 1
v -0.5 0.5 1
f 1 4 3 2
f 5 6 7 8
f 1 2 6 5
f 2 3 7 6
f 3 4 8 7
f 4 1 5 8
"""


def make_good(folder: Path, count: int = 5) -> list[Path]:
    """Write ``count`` valid cube models and return their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(count):
        path = folder / f"good{i}.obj"
        path.write_text(CUBE)
        paths.append(path)
    return paths


def make_defects(folder: Path) -> list[Path]:
    """Write cubes with open edges (a face removed) and an inverted-normal cube."""
    folder.mkdir(parents=True, exist_ok=True)
    lines = CUBE.splitlines()
    open_edges = folder / "open-edges.obj"
    open_edges.write_text("\n".join(lines[:-1]) + "\n")
    inverted = folder / "normals-inverted.obj"
    flipped = [
        "f " + " ".join(reversed(line[2:].split())) if line.startswith("f ") else line
        for line in lines
    ]
    inverted.write_text("\n".join(flipped) + "\n")
    return [open_edges, inverted]
