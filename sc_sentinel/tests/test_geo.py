import pandas as pd
from sc_sentinel.geo import haversine_km, add_nearest_power_candidates


def test_haversine_zero_and_distance():
    assert haversine_km(48.0, 2.0, 48.0, 2.0) == 0
    assert 110 < haversine_km(0, 0, 1, 0) < 112


def test_nearby_candidates_flag_distance_and_caveat():
    facilities = pd.DataFrame([{
        "facility_id": "F1", "facility_name": "Mine", "latitude": 0.0, "longitude": 0.0,
        "facility_stage": "Mine", "province": "Jiangxi", "coordinate_precision": "approximate centroid"
    }])
    assets = pd.DataFrame([{
        "power_asset_id": "P1", "power_asset_name": "Plant", "latitude": 0.0, "longitude": 0.1,
        "fuel_type": "coal", "source": "test"
    }])
    out = add_nearest_power_candidates(facilities, assets, max_radius_km=20)
    assert len(out) == 1
    assert out.iloc[0].distance_band == "0-25 km"
    assert "ne prouve pas" in out.iloc[0].interpretation
