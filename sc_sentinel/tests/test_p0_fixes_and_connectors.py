from pathlib import Path
import numpy as np
import pandas as pd

from sc_sentinel.facilities import load_facilities, classify_coordinate_quality
from sc_sentinel.sources.ember import normalize_ember_csv, make_province_fuel_series
from sc_sentinel.sources.climate_trace import filter_near_facilities, select_balanced_asset_ids
from sc_sentinel.sources.eurostat_comext import parse_eurostat_jsonstat
from sc_sentinel.sources.gacc_customs import normalize_gacc_customs_csv
from sc_sentinel.analysis.correlation import (
    lagged_correlations,
    monthly_nearby_power_proxy,
    national_energy_for_join,
)
from sc_sentinel.pipeline import analyze
from sc_sentinel.analysis.regime_backtest import causal_yoy_mad_cusum, causal_seasonal_level_mad


def test_grid_operator_boundary_blocks_sgcc_csg_cross_pairing():
    facilities = pd.DataFrame([{
        "facility_id": "FAC-0020",
        "facility_name": "Jiangxi Xianglu Tungsten",
        "province": "Jiangxi",
        "country": "China",
        "latitude": 25.40,
        "longitude": 114.37,
    }])
    assets = [
        {"id": "ct_jx", "name": "Ganzhou Coal Plant", "gadmId": "CHN.17_1", "centroid": {"latitude": 25.55, "longitude": 114.50}},
        {"id": "ct_gd", "name": "Shaoguan CSG Plant", "gadmId": "CHN.6_1", "centroid": {"latitude": 25.10, "longitude": 114.30}},
    ]
    filtered = filter_near_facilities(assets, facilities, radius_km=100, same_grid_only=True)
    assert filtered["ct_source_id"].tolist() == ["ct_jx"]
    unfiltered = filter_near_facilities(assets, facilities, radius_km=100, same_grid_only=False)
    assert set(unfiltered["ct_source_id"]) == {"ct_jx", "ct_gd"}
    assert bool(unfiltered.loc[unfiltered.ct_source_id == "ct_gd", "cross_grid_warning"].iloc[0]) is True


def test_round_robin_asset_selection_prevents_isolated_site_starvation():
    nearby = pd.DataFrame([
        {"facility_id": "GANZHOU-1", "ct_source_id": "p1", "distance_km": 5.0},
        {"facility_id": "GANZHOU-1", "ct_source_id": "p2", "distance_km": 8.0},
        {"facility_id": "GANZHOU-1", "ct_source_id": "p3", "distance_km": 12.0},
        {"facility_id": "FUGU-MG-1", "ct_source_id": "p_fugu", "distance_km": 42.0},
    ])
    selected = select_balanced_asset_ids(nearby, max_assets=2)
    assert set(selected) == {"p1", "p_fugu"}


def test_ember_category_variable_long_format_keeps_hydro_and_coal(tmp_path):
    csv_path = tmp_path / "ember_long.csv"
    pd.DataFrame({
        "Area": ["Hunan", "Hunan", "Hunan"],
        "Date": ["2022-08-01", "2022-08-01", "2022-08-01"],
        "Category": ["Electricity generation", "Electricity generation", "Electricity generation"],
        "Subcategory": ["Fuel", "Fuel", "Total"],
        "Variable": ["Coal", "Hydro", "Total generation"],
        "Unit": ["TWh", "TWh", "TWh"],
        "Value": [12.0, 4.0, 16.0],
    }).to_csv(csv_path, index=False)
    norm = normalize_ember_csv(csv_path)
    assert set(norm["electricity_source"]) == {"Coal", "Hydro", "Total generation"}
    fuels = make_province_fuel_series(norm, fuels=("hydro", "coal"))
    metrics = dict(zip(fuels["energy_metric"], fuels["energy_value"]))
    assert metrics["province_hydro_electricity_generation"] == 4.0
    assert metrics["province_coal_electricity_generation"] == 12.0
    assert abs(metrics["province_hydro_share_pct"] - 25.0) < 1e-6


def test_national_energy_excludes_incomplete_province_months():
    totals = pd.DataFrame({
        "province": ["Jiangxi", "Shaanxi", "Jiangxi", "Shaanxi", "Jiangxi"],
        "date": pd.to_datetime(["2024-01-01", "2024-01-01", "2024-02-01", "2024-02-01", "2024-03-01"]),
        "generation_twh": [10.0, 20.0, 11.0, 21.0, 12.0],
    })
    nat = national_energy_for_join(totals, require_complete_panel=True)
    assert len(nat) == 2
    assert pd.Timestamp("2024-03-01") not in set(nat["date"])


def test_balanced_panel_proxy_ignores_late_entering_power_asset():
    monthly = pd.DataFrame({
        "ct_source_id": ["p_steady", "p_steady", "p_steady", "p_new"],
        "date": pd.to_datetime(["2023-01-01", "2023-02-01", "2023-03-01", "2023-03-01"]),
        "emissions_quantity": [100.0, 100.0, 100.0, 500.0],
        "emissions_unit": ["tCO2e"] * 4,
        "gas": ["co2e_100yr"] * 4,
    })
    nearby = pd.DataFrame({
        "facility_id": ["M1", "M1"],
        "province": ["Shaanxi", "Shaanxi"],
        "ct_source_id": ["p_steady", "p_new"],
        "distance_km": [10.0, 25.0],
    })
    proxy = monthly_nearby_power_proxy(monthly, nearby, balanced_panel_only=True)
    assert proxy["energy_value"].tolist() == [100.0, 100.0, 100.0]
    assert proxy["panel_balanced"].all()


def test_lagged_correlations_multi_metric_inf_safety_fdr_and_bitemporal_guard():
    dates = pd.date_range("2021-01-01", periods=24, freq="MS")
    rng = np.random.default_rng(42)
    hydro = np.abs(rng.normal(10.0, 2.0, 24))
    hydro[5] = 0.0  # Génère un +inf sur pct_change au mois suivant -> ne doit pas planter !
    coal = rng.normal(30.0, 3.0, 24)
    mg_export = hydro * 2.0 + rng.normal(0.0, 0.2, 24)

    en = pd.concat([
        pd.DataFrame({"region": "Shaanxi", "date": dates, "energy_value": hydro,
                      "energy_metric": "province_hydro", "energy_source": "Ember"}),
        pd.DataFrame({"region": "Shaanxi", "date": dates, "energy_value": coal,
                      "energy_metric": "province_coal", "energy_source": "Ember"}),
    ], ignore_index=True)
    tw = pd.DataFrame({
        "region": "Shaanxi",
        "date": dates,
        "value": mg_export,
        "metric": "GACC_export_Mg_unwrought_998_HS81041100",
        "unit": "t",
        "data_level": "trade_proxy",
        "source": "GACC",
        "available_at": dates + pd.Timedelta(days=50),
    })

    res = lagged_correlations(en, tw, min_observations=18, lags=(0, 1))
    assert set(res["energy_metric"]) == {"province_hydro", "province_coal"}
    assert res["is_trade_proxy"].all()
    assert "spearman_q_fdr_bh" in res.columns
    valid = res.dropna(subset=["spearman_p"])
    assert (valid["spearman_q_fdr_bh"] >= valid["spearman_p"] - 1e-12).all()

    # Garde-fou anti-fuite temporelle : à mi-2022, moins de 18 mois sont effectivement publiés (available_at)
    res_cutoff = lagged_correlations(en, tw, min_observations=18, lags=(0,), as_of_date="2022-04-01")
    assert (res_cutoff["status"] == "insufficient_observations").all()


def test_pipeline_analyze_routes_trade_proxy_and_connectors(tmp_path):
    # Prépare arborescence minimale pour tester analyze() sur trade_proxy provincial et UE27
    (tmp_path / "config").mkdir()
    (tmp_path / "data/processed").mkdir(parents=True)
    (tmp_path / "data/raw/tungsten").mkdir(parents=True)
    (tmp_path / "config/settings.yaml").write_text(
        "paths:\n"
        "  tungsten_production: data/raw/tungsten/tungsten_production_monthly.csv\n"
        "analysis:\n"
        "  minimum_months_for_correlation: 12\n"
        "  lags_months: [0, 1, 2]\n",
        encoding="utf-8",
    )
    dates = pd.date_range("2021-01-01", periods=20, freq="MS")
    ember_totals = pd.DataFrame({
        "province": ["Shaanxi"] * 20 + ["Jiangxi"] * 20,
        "date": list(dates) * 2,
        "generation_twh": list(np.linspace(15, 25, 20)) + list(np.linspace(10, 18, 20)),
    })
    ember_totals.to_csv(tmp_path / "data/processed/ember_province_total_generation.csv", index=False)

    # Test parseur GACC (chinois -> anglais, kg -> tonnes)
    gacc_raw = tmp_path / "gacc_sample.csv"
    pd.DataFrame({
        "数据年月": [d.strftime("%Y%m") for d in dates],
        "商品编码": ["81041100"] * 20,
        "收发货人注册地": ["陕西省"] * 20,
        "第一数量": [int(v * 1000) for v in np.linspace(1000, 2000, 20)],
        "第一计量单位": ["千克"] * 20,
    }).to_csv(gacc_raw, index=False, encoding="utf-8-sig")
    gacc_df = normalize_gacc_customs_csv(gacc_raw, flow_direction="export")
    assert gacc_df["region"].iloc[0] == "Shaanxi"
    assert gacc_df["value"].iloc[0] == 1000.0

    # Test parseur JSON-stat Eurostat Comext (100kg -> tonnes)
    payload = {
        "value": {str(i): float((i + 10) * 100) for i in range(20)},
        "dimension": {"time": {"category": {"index": {d.strftime("%Y-%m"): i for i, d in enumerate(dates)}}}},
    }
    eu_df = parse_eurostat_jsonstat(payload, product_code="28418000")
    assert eu_df["region"].iloc[0] == "EU27_from_China"
    assert eu_df["value"].iloc[0] == 100.0

    combined = pd.concat([gacc_df, eu_df], ignore_index=True)
    combined.to_csv(tmp_path / "data/raw/tungsten/tungsten_production_monthly.csv", index=False)
    outcome = analyze(tmp_path)
    assert outcome["status"] == "ok"
    assert outcome["rows"] > 0


def test_magnesium_and_poc_cv_inventories_present_and_valid():
    root = Path(__file__).resolve().parents[1]
    facilities = load_facilities(
        root / "config/user_china_tungsten_facilities.csv",
        root / "config/usgs_tungsten_mines_2026.csv",
        extra_csvs=[root / "config/user_china_magnesium_facilities.csv"],
    )
    assert (facilities["mineral"] == "Magnesium").sum() == 30
    assert (facilities["mineral"] == "Tungsten").sum() == 32
    assert classify_coordinate_quality("verified_polygon from Maus v2") == "verified_polygon"

    poc_cv = pd.read_csv(root / "config/poc_cv_sites_validated.csv")
    assert len(poc_cv) == 5
    assert set(poc_cv["site_id"]) == {"POC-CV-01", "POC-CV-02", "POC-CV-03", "POC-CV-04", "POC-CV-05"}


def test_causal_detectors_have_strictly_zero_lookahead_leakage():
    dates = pd.date_range("2018-01-01", periods=60, freq="MS")
    rng = np.random.default_rng(7)
    base_vals = pd.Series(20.0 + np.sin(np.arange(60) * 2 * np.pi / 12) * 3.0 + rng.normal(0, 0.5, 60), index=dates)
    shocked_future = base_vals.copy()
    # Choc massif injecté après le mois 45 : ne doit changer AUCUN score des mois <= 45 !
    shocked_future.iloc[46:] *= 0.1

    d1 = causal_yoy_mad_cusum(base_vals, min_history_months=24)
    d2 = causal_yoy_mad_cusum(shocked_future, min_history_months=24)
    pd.testing.assert_series_equal(d1["z_mad"].iloc[:45], d2["z_mad"].iloc[:45])

    s1 = causal_seasonal_level_mad(base_vals, min_seasonal_obs=6)
    s2 = causal_seasonal_level_mad(shocked_future, min_seasonal_obs=6)
    pd.testing.assert_series_equal(s1["z_mad"].iloc[:46], s2["z_mad"].iloc[:46])

