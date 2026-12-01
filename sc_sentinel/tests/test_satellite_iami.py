import numpy as np
import pandas as pd

from sc_sentinel.analysis.iami import compute_iami_series
from sc_sentinel.sources.satellite_stac import build_rural_background_box, _select_monthly_best_items


def test_iami_confidence_is_zero_without_verified_polygon():
    dates = pd.date_range("2021-01-01", periods=10, freq="MS")
    df = pd.DataFrame({
        "observation_date": dates,
        "delta_lst_hotspot_c": [12.0] * 10,
        "coordinate_quality": ["approximate"] * 10,
        "scene_cloud_pct": [5.0] * 10,
        "valid_pixel_pct": [100.0] * 10,
    })
    out = compute_iami_series(df, signal_col="delta_lst_hotspot_c", min_history=4)
    assert (out["iami_data_confidence"] == 0.0).all()


def test_iami_is_strictly_causal_and_detects_thermal_shutdown():
    dates = pd.date_range("2020-01-15", periods=24, freq="MS")
    temps = [14.0 + (i % 3) * 0.4 for i in range(24)]
    temps[20] = 2.0  # Chute thermique brutale d'arrêt de four (-12 °C)
    df = pd.DataFrame({
        "observation_date": dates,
        "delta_lst_hotspot_c": temps,
        "coordinate_quality": ["verified_polygon"] * 24,
        "scene_cloud_pct": [8.0] * 24,
        "valid_pixel_pct": [98.0] * 24,
    })
    res1 = compute_iami_series(df, signal_col="delta_lst_hotspot_c", min_history=6)
    assert res1.loc[20, "iami_anomaly_score"] < -3.0
    assert res1.loc[20, "iami_activity_index"] == 0.0
    assert res1.loc[20, "iami_data_confidence"] > 0.5

    # Modifier le futur après t=15 ne doit rien changer aux scores <= 15
    df_fut = df.copy()
    df_fut.loc[16:, "delta_lst_hotspot_c"] = 50.0
    res2 = compute_iami_series(df_fut, signal_col="delta_lst_hotspot_c", min_history=6)
    pd.testing.assert_series_equal(res1["iami_anomaly_score"].iloc[:16], res2["iami_anomaly_score"].iloc[:16])


def test_background_box_and_monthly_cloud_selection():
    poly = {"type": "Polygon", "coordinates": [[[111.14, 39.24], [111.16, 39.24], [111.16, 39.26], [111.14, 39.26], [111.14, 39.24]]]}
    bg = build_rural_background_box(poly)
    assert bg["type"] == "Polygon"
    assert bg["coordinates"][0][0][0] > 111.16

    items = [
        {"id": "cloudy", "properties": {"datetime": "2021-09-05T03:00:00Z", "eo:cloud_cover": 22.0}},
        {"id": "clear", "properties": {"datetime": "2021-09-21T03:00:00Z", "eo:cloud_cover": 2.5}},
    ]
    best = _select_monthly_best_items(items, max_per_month=1)
    assert [x["id"] for x in best] == ["clear"]
