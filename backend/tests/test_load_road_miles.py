"""Tests for the road miles ETL."""

from etl.load_road_miles import METERS_PER_MILE, RESOURCE_ID


class TestConstants:
    def test_meters_per_mile(self):
        assert METERS_PER_MILE == 1609.344

    def test_resource_id_is_set(self):
        assert len(RESOURCE_ID) > 0



class TestFetchAggregated:
    def test_groups_counts_and_converts_to_miles(self, monkeypatch):
        from etl import load_road_miles as mod

        rows = [
            {"County_label": "ALAMEDA", "F_System": "1", "Shape_Length": "1609.344"},
            {"County_label": "ALAMEDA", "F_System": "1", "Shape_Length": "1609.344"},
            {"County_label": "ALAMEDA", "F_System": "7", "Shape_Length": "804.672"},
            {"County_label": "", "F_System": "1", "Shape_Length": "999"},       # no county
            {"County_label": "MARIN", "F_System": "", "Shape_Length": "999"},   # no road type
            {"County_label": "MARIN", "F_System": "3", "Shape_Length": "bad"},  # junk length
        ]
        monkeypatch.setattr(mod, "fetch_resource_csv", lambda rid: rows)

        out = mod.fetch_aggregated()

        assert out == [
            {"County_label": "ALAMEDA", "F_System": "1", "segment_count": 2, "total_miles": 2.0},
            {"County_label": "ALAMEDA", "F_System": "7", "segment_count": 1, "total_miles": 0.5},
        ]
