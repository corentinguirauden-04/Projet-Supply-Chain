import numpy as np
import pandas as pd

from sc_sentinel.analysis.fusion_engine import _build_monthly_port_stress, compute_multisource_fusion


def test_port_stress_filters_incomplete_month_and_detects_export_drop():
    dates = pd.date_range("2019-01-01", periods=36, freq="MS")
    exports = [100000.0 + (i % 12) * 2000.0 for i in range(36)]
    exports[32] = 40000.0  # Chute massive des exports portuaires (-60%)
    pm = pd.DataFrame({
        "target_name": ["Tianjin"] * 36 + ["Qingdao"] * 36,
        "portid": ["p1"] * 36 + ["p2"] * 36,
        "role": ["china_export"] * 72,
        "linked_minerals": ["Magnesium"] * 72,
        "date": list(dates) * 2,
        "days_observed": [30] * 35 + [10] + [30] * 35 + [10],  # Dernier mois incomplet (10 j) doit être exclu !
        "export_mt_sum": exports + exports,
        "portcalls_sum": [300] * 36 + [300] * 36,
        "available_at": list(dates + pd.Timedelta(days=37)) * 2,
    })
    res = _build_monthly_port_stress(pm)
    mg = res[res["mineral"] == "Magnesium"].set_index("date")
    assert pd.Timestamp("2021-12-01") not in mg.index  # Mois incomplet de 10 jours bien exclu
    assert mg.loc[pd.Timestamp("2021-09-01"), "port_stress_score"] > 3.0


def test_fusion_engine_corroboration_reduces_single_source_noise(tmp_path):
    (tmp_path / "reports").mkdir()
    (tmp_path / "data/processed").mkdir(parents=True)
    dates = pd.date_range("2021-01-01", periods=12, freq="MS")
    # 3 alertes monosources (mois 2, 5, 8) mais SEUL le mois 8 est corroboré par le satellite !
    en_stress = [0.3, 0.4, 2.1, 0.2, 0.5, 1.9, 0.4, 0.3, 2.3, 0.2, 0.3, 0.4]
    pd.DataFrame({
        "date": dates,
        "mineral": ["Magnesium"] * 12,
        "top_provinces": ["Shaanxi (47%)"] * 12,
        "z_total_yoy": [-v for v in en_stress],
        "z_hydro_share_yoy": [0.0] * 12,
        "grid_stress_score": en_stress,
        "ember_available_at": dates + pd.Timedelta(days=55),
    }).to_csv(tmp_path / "reports/exp1_upstream_energy_regimes_REAL.csv", index=False)

    sat_anom = [0.1, -0.2, 0.3, 0.0, -0.1, 0.2, -0.3, 0.1, -2.8, 0.2, 0.0, -0.1]
    pd.DataFrame({
        "site_id": ["POC-CV-04"] * 12,
        "observation_date": dates + pd.Timedelta(days=20),
        "available_at": dates + pd.Timedelta(days=23),
        "iami_activity_index": [55.0] * 8 + [12.0] + [60.0] * 3,
        "iami_anomaly_score": sat_anom,
        "iami_data_confidence": [0.65] * 12,
    }).to_csv(tmp_path / "data/processed/poc_cv_landsat_thermal_iami_REAL.csv", index=False)

    out = compute_multisource_fusion(tmp_path)
    st = out["corroboration_summary"]["Magnesium"]
    assert st["single_source_alert_months"] == 3
    assert st["corroborated_2plus_months"] == 1
    assert st["false_alarm_noise_reduction_pct"] > 50.0
    fused = pd.read_csv(out["outputs"]["fusion_csv"])
    assert fused.loc[8, "alert_level"] == "ELEVE_CORROBORE"
    assert fused.loc[2, "alert_level"] == "PRE_ALERTE_MONOSOURCE"
    # Noisy-OR : corroboration (Ember 0.80 + Satellite 0.65) doit AUGMENTER la confiance au-dessus de max(0.80, 0.65)
    # 1 - (1 - 0.80) * (1 - 0.65) = 0.93
    assert fused.loc[8, "global_confidence"] == 0.93
    # Monosource Ember : reste à la confiance propre d'Ember (0.80) sans être tirée vers le bas par le satellite
    assert fused.loc[2, "global_confidence"] == 0.80
    # Mois calme : couverture d'observation = max des capteurs disponibles (0.80)
    assert fused.loc[0, "global_confidence"] == 0.80


def test_fusion_noisy_or_cross_month_corroboration_raises_confidence(tmp_path):
    """Vérifie qu'un capteur satellite (c=0.35) à t-1 corroboré par Ember (c=0.80) à t
    donne une confiance Noisy-OR = 1 - (1-0.80)*(1-0.35) = 0.87 (> 0.80), jamais abaissée."""
    (tmp_path / "reports").mkdir()
    (tmp_path / "data/processed").mkdir(parents=True)
    dates = pd.date_range("2021-08-01", periods=3, freq="MS")
    pd.DataFrame({
        "date": dates,
        "mineral": ["Magnesium"] * 3,
        "top_provinces": ["Shaanxi (47%)"] * 3,
        "z_total_yoy": [-0.2, -0.5, -2.4],
        "z_hydro_share_yoy": [0.0, 0.0, 0.0],
        "grid_stress_score": [0.2, 0.5, 2.4],
        "ember_available_at": dates + pd.Timedelta(days=55),
    }).to_csv(tmp_path / "reports/exp1_upstream_energy_regimes_REAL.csv", index=False)

    pd.DataFrame({
        "site_id": ["POC-CV-04"] * 3,
        "observation_date": dates + pd.Timedelta(days=20),
        "available_at": dates + pd.Timedelta(days=23),
        "iami_activity_index": [55.0, 16.0, 50.0],
        "iami_anomaly_score": [0.1, -2.7, -0.2],
        "iami_data_confidence": [0.35, 0.35, 0.35],
    }).to_csv(tmp_path / "data/processed/poc_cv_landsat_thermal_iami_REAL.csv", index=False)

    out = compute_multisource_fusion(tmp_path)
    fused = pd.read_csv(out["outputs"]["fusion_csv"])
    # Mois 1 (sept 2021) : pré-alerte monosource satellite -> confiance propre du satellite (0.35)
    assert fused.loc[1, "alert_level"] == "PRE_ALERTE_MONOSOURCE"
    assert fused.loc[1, "global_confidence"] == 0.35
    # Mois 2 (oct 2021) : Ember confirme le choc satellite de t-1 -> Noisy-OR = 0.87
    assert fused.loc[2, "alert_level"] == "ELEVE_CORROBORE"
    assert fused.loc[2, "global_confidence"] == 0.87
