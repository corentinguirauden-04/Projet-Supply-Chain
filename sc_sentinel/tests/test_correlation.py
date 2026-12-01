import numpy as np
import pandas as pd
from sc_sentinel.analysis.correlation import lagged_correlations, monthly_nearby_power_proxy


def test_lag_meaning_energy_leads_tungsten_by_two_months():
    dates = pd.date_range("2020-01-01", periods=48, freq="MS")
    rng = np.random.default_rng(5)
    energy = rng.normal(size=48)
    tungsten = np.full(48, np.nan)
    tungsten[2:] = energy[:-2]
    e = pd.DataFrame({"region": "Jiangxi", "date": dates, "energy_value": energy,
                      "energy_metric": "province_generation", "energy_source": "test"})
    t = pd.DataFrame({"region": "Jiangxi", "date": dates, "value": tungsten,
                      "metric": "WO3_concentrate", "unit": "t WO3", "data_level": "province", "source": "test"}).dropna()
    result = lagged_correlations(e, t, min_observations=18, lags=(0, 1, 2, 3))
    row = result[(result["transform"] == "levels") & (result.energy_lead_months == 2)].iloc[0]
    assert row.spearman_r > 0.95


def test_monthly_climate_trace_proxy_uses_emissions_not_generation():
    monthly = pd.DataFrame({
        "ct_source_id": ["p1", "p1"], "date": pd.to_datetime(["2024-01-01", "2024-02-01"]),
        "emissions_quantity": [10.0, 8.0], "emissions_unit": ["tCO2e", "tCO2e"], "gas": ["co2e_100yr", "co2e_100yr"]
    })
    nearby = pd.DataFrame({
        "facility_id": ["M1"], "province": ["Jiangxi"], "ct_source_id": ["p1"], "distance_km": [10.0]
    })
    result = monthly_nearby_power_proxy(monthly, nearby)
    assert result.energy_value.tolist() == [10.0, 8.0]
    assert result.energy_metric.iloc[0] == "nearby_power_asset_monthly_emissions_proxy"
    assert "ne représente ni MWh" in result.interpretation.iloc[0]
