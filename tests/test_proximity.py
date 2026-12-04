"""Unit tests for spatial proximity and WGS84 geometry helpers."""

from __future__ import annotations

import math

import pytest

from custom_components.moreton_bay.proximity import (
    KM_PER_DEG_LAT,
    bbox_envelope,
    bbox_envelope_str,
    count_nearby,
    feature_centroid,
    haversine_km,
)


class TestHaversine:
    """Tests for haversine_km great-circle distance."""

    def test_zero_distance(self) -> None:
        assert haversine_km(-27.2297, 153.1125, -27.2297, 153.1125) == pytest.approx(
            0.0, abs=1e-9
        )

    def test_redcliffe_to_brisbane_cbd(self) -> None:
        # Redcliffe (-27.2297, 153.1125) to Brisbane CBD (-27.4698, 153.0251) ~ 28 km.
        dist = haversine_km(-27.2297, 153.1125, -27.4698, 153.0251)
        assert 27.5 < dist < 28.5
        # Symmetric
        assert haversine_km(-27.4698, 153.0251, -27.2297, 153.1125) == pytest.approx(
            dist
        )

    def test_antipodal_clamping(self) -> None:
        dist = haversine_km(0.0, 0.0, 0.0, 180.0)
        assert dist == pytest.approx(math.pi * 6371.0088, rel=1e-4)


class TestBboxEnvelope:
    """Tests for bbox_envelope and cos(lat) longitude scaling."""

    def test_cos_lat_scaling_at_redcliffe(self) -> None:
        lat, lon, radius_km = -27.2297, 153.1125, 10.0
        xmin, ymin, xmax, ymax = bbox_envelope(lat, lon, radius_km)

        expected_dlat = radius_km / KM_PER_DEG_LAT
        expected_dlon = radius_km / (KM_PER_DEG_LAT * math.cos(math.radians(lat)))

        assert ymax - lat == pytest.approx(expected_dlat)
        assert lat - ymin == pytest.approx(expected_dlat)
        assert xmax - lon == pytest.approx(expected_dlon)
        assert lon - xmin == pytest.approx(expected_dlon)
        # Longitude span in degrees must exceed latitude span away from equator.
        assert (xmax - xmin) > (ymax - ymin)

    def test_equator_equal_dlat_dlon(self) -> None:
        xmin, ymin, xmax, ymax = bbox_envelope(0.0, 150.0, 11.132)
        assert (xmax - xmin) == pytest.approx(ymax - ymin, rel=1e-6)

    def test_bbox_envelope_str_format(self) -> None:
        result = bbox_envelope_str(-27.2297, 153.1125, 5.0)
        parts = [float(p) for p in result.split(",")]
        assert len(parts) == 4
        assert parts[0] < 153.1125 < parts[2]
        assert parts[1] < -27.2297 < parts[3]


class TestFeatureCentroid:
    """Tests for feature_centroid across ArcGIS and GeoJSON geometries."""

    def test_arcgis_point(self) -> None:
        assert feature_centroid({"x": 153.1125, "y": -27.2297}) == (-27.2297, 153.1125)

    def test_arcgis_multipoint(self) -> None:
        geom = {"points": [[153.0, -27.0], [153.2, -27.4]]}
        lat, lon = feature_centroid(geom) or (0.0, 0.0)
        assert lat == pytest.approx(-27.2)
        assert lon == pytest.approx(153.1)

    def test_arcgis_polyline(self) -> None:
        geom = {"paths": [[[153.0, -27.0], [153.4, -27.2]]]}
        lat, lon = feature_centroid(geom) or (0.0, 0.0)
        assert lat == pytest.approx(-27.1)
        assert lon == pytest.approx(153.2)

    def test_arcgis_polygon(self) -> None:
        geom = {
            "rings": [
                [
                    [153.0, -27.0],
                    [153.2, -27.0],
                    [153.2, -27.2],
                    [153.0, -27.2],
                ]
            ]
        }
        lat, lon = feature_centroid(geom) or (0.0, 0.0)
        assert lat == pytest.approx(-27.1)
        assert lon == pytest.approx(153.1)

    def test_geojson_point(self) -> None:
        geom = {"type": "Point", "coordinates": [153.1125, -27.2297]}
        assert feature_centroid(geom) == (-27.2297, 153.1125)

    def test_geojson_polygon(self) -> None:
        geom = {
            "type": "Polygon",
            "coordinates": [
                [
                    [153.0, -27.0],
                    [153.2, -27.0],
                    [153.2, -27.2],
                    [153.0, -27.2],
                ]
            ],
        }
        lat, lon = feature_centroid(geom) or (0.0, 0.0)
        assert lat == pytest.approx(-27.1)
        assert lon == pytest.approx(153.1)

    def test_geojson_multipolygon(self) -> None:
        geom = {
            "type": "MultiPolygon",
            "coordinates": [
                [[[153.0, -27.0], [153.0, -27.2]]],
                [[[153.4, -27.2], [153.4, -27.4]]],
            ],
        }
        lat, lon = feature_centroid(geom) or (0.0, 0.0)
        assert lat == pytest.approx(-27.2)
        assert lon == pytest.approx(153.2)

    def test_invalid_or_empty_geometry_returns_none(self) -> None:
        assert feature_centroid(None) is None
        assert feature_centroid({}) is None
        assert feature_centroid({"x": "bad", "y": -27.0}) is None
        assert feature_centroid({"type": "Point", "coordinates": [153.0]}) is None
        assert feature_centroid({"type": "Unknown", "coordinates": [1, 2]}) is None


class TestCountNearby:
    """Tests for count_nearby filtering, sorting, and non-truncation."""

    def test_no_silent_truncation_and_sorted(self) -> None:
        # 25 features all within 3 km of Redcliffe, plus 1 far feature and 1 invalid.
        features = [
            {
                "attributes": {"id": i},
                "geometry": {
                    "x": 153.1125,
                    "y": -27.2297 + (25 - i) * 0.001,  # reversed order
                },
            }
            for i in range(25)
        ]
        features.append(
            {
                "attributes": {"id": "far"},
                "geometry": {"x": 152.0, "y": -26.0},
            }
        )
        features.append({"attributes": {"id": "bad"}, "geometry": None})

        result = count_nearby(
            features,
            latitude=-27.2297,
            longitude=153.1125,
            radius_km=5.0,
        )
        # All 25 nearby features returned (no silent cap at 10/15/20).
        assert len(result) == 25
        distances = [item["distance_km"] for item in result]
        assert distances == sorted(distances)
        assert result[0]["id"] == 24
        assert result[-1]["id"] == 0

    def test_explicit_limit_truncates(self) -> None:
        features = [
            {
                "properties": {"name": f"feat-{i}"},
                "geometry": {"type": "Point", "coordinates": [153.1125, -27.2297]},
            }
            for i in range(10)
        ]
        limited = count_nearby(
            features,
            latitude=-27.2297,
            longitude=153.1125,
            radius_km=5.0,
            limit=3,
        )
        assert len(limited) == 3
