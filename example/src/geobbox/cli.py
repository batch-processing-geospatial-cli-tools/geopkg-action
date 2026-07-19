"""Command line interface for geobbox."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from geobbox.bbox import GeometryError, bbox_of


def main(argv: Sequence[str] | None = None) -> int:
    """Print the bounding box of a GeoJSON geometry given inline or as a file."""
    parser = argparse.ArgumentParser(prog="geobbox", description=__doc__)
    parser.add_argument("geometry", help="GeoJSON geometry, or '@path/to/file.geojson'")
    args = parser.parse_args(argv)

    raw = args.geometry
    if raw.startswith("@"):
        path = Path(raw[1:])
        if not path.is_file():
            print(f"geobbox: no such file: {path}", file=sys.stderr)
            return 2
        raw = path.read_text(encoding="utf-8")

    try:
        geometry = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"geobbox: input is not valid JSON: {exc}", file=sys.stderr)
        return 2

    try:
        box = bbox_of(geometry)
    except GeometryError as exc:
        print(f"geobbox: {exc}", file=sys.stderr)
        return 1

    print(" ".join(f"{value:.6f}" for value in box.as_tuple()))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
