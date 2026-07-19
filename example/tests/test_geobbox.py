"""Tests for the example project, run by the self-test workflow."""

from __future__ import annotations

import json

import pytest

from geobbox.bbox import BBox, GeometryError, bbox_of
from geobbox.cli import main

POLYGON = {
    "type": "Polygon",
    "coordinates": [[[7.0, 46.0], [8.0, 46.0], [8.0, 47.0], [7.0, 47.0], [7.0, 46.0]]],
}


def test_point_bbox_is_degenerate():
    assert bbox_of({"type": "Point", "coordinates": [7.4, 46.9]}) == BBox(
        7.4, 46.9, 7.4, 46.9
    )


def test_polygon_bbox():
    assert bbox_of(POLYGON).as_tuple() == (7.0, 46.0, 8.0, 47.0)


def test_geometry_collection_unions_members():
    collection = {
        "type": "GeometryCollection",
        "geometries": [POLYGON, {"type": "Point", "coordinates": [10.0, 45.0]}],
    }
    assert bbox_of(collection).as_tuple() == (7.0, 45.0, 10.0, 47.0)


@pytest.mark.parametrize(
    "geometry",
    [
        {"coordinates": [[1, 2]]},
        {"type": "Point"},
        {"type": "GeometryCollection", "geometries": []},
    ],
)
def test_bad_geometries_raise(geometry):
    with pytest.raises(GeometryError):
        bbox_of(geometry)


def test_cli_reads_a_file(tmp_path, capsys):
    path = tmp_path / "shape.geojson"
    path.write_text(json.dumps(POLYGON), encoding="utf-8")
    assert main([f"@{path}"]) == 0
    assert capsys.readouterr().out.strip() == "7.000000 46.000000 8.000000 47.000000"


def test_cli_reports_missing_file(tmp_path, capsys):
    assert main([f"@{tmp_path / 'nope.geojson'}"]) == 2
    assert "no such file" in capsys.readouterr().err


def test_cli_reports_invalid_json(capsys):
    assert main(["{not json"]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_cli_reports_invalid_geometry(capsys):
    assert main(['{"type": "Point"}']) == 1
    assert "no coordinates" in capsys.readouterr().err
