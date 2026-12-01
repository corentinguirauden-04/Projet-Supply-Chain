import numpy as np
import pandas as pd

from sc_sentinel.sources.news_sensor import (
    SupplyChainNewsClassifier,
    evaluate_classifier_cv,
    build_monthly_press_stress,
)
from sc_sentinel.analysis.iami import compute_iami_series


def test_supply_chain_news_classifier_distinguishes_shocks_from_calm_and_offtopic():
    clf = SupplyChainNewsClassifier()
    p_export, pol_export, cat_export = clf.classify_article(
        "China imposes strict export controls on tungsten and dysprosium metals"
    )
    assert p_export >= 0.70
    assert pol_export == "MAUVAISE_NOUVELLE_ACHETEUR"
    assert cat_export == "CONTROLE_EXPORT"

    # Piège classique du sentiment financier : flambée des prix par pénurie = RISQUE acheteur !
    p_spike, _, cat_spike = clf.classify_article(
        "Magnesium prices skyrocket to record high amid acute Fugu smelter shortage"
    )
    assert p_spike >= 0.70
    assert cat_spike == "PENURIE_MARCHE"

    # Hausse de capacité / reprise = calme / détente
    p_calm, _, _ = clf.classify_article(
        "Baowu Magnesium ramps up new plant capacity as power supply stabilizes"
    )
    assert p_calm < 0.40

    # Hors sujet nutritionnel = filtré automatiquement
    p_off, pol_off, cat_off = clf.classify_article(
        "Best dietary magnesium glycinate vitamin supplement for better sleep"
    )
    assert p_off < 0.05
    assert cat_off == "HORS_SUJET"

    cv = evaluate_classifier_cv(n_splits=5)
    assert cv["f1_score"] >= 0.85


def test_monthly_press_stress_is_bounded_and_causal():
    articles = pd.DataFrame([
        {
            "mineral": "Tungsten",
            "published_at": "2025-02-04 09:00:00",
            "available_at": "2025-02-04 09:00:00",
            "date": "2025-02-01",
            "title": "China expands tungsten mineral export controls after tariffs",
            "publisher": "Reuters",
            "url": "https://example.com/1",
            "p_supply_shock": 0.88,
            "polarity_label": "MAUVAISE_NOUVELLE_ACHETEUR",
            "shock_category": "CONTROLE_EXPORT",
        },
        {
            "mineral": "Tungsten",
            "published_at": "2025-02-05 11:00:00",
            "available_at": "2025-02-05 11:00:00",
            "date": "2025-02-01",
            "title": "Buyers scramble as tungsten APT exports restricted by Beijing",
            "publisher": "Bloomberg",
            "url": "https://example.com/2",
            "p_supply_shock": 0.86,
            "polarity_label": "MAUVAISE_NOUVELLE_ACHETEUR",
            "shock_category": "CONTROLE_EXPORT",
        },
        {
            "mineral": "Tungsten",
            "published_at": "2025-02-06 14:00:00",
            "available_at": "2025-02-06 14:00:00",
            "date": "2025-02-01",
            "title": "Tungsten supply crisis threatens European tooling makers",
            "publisher": "FT",
            "url": "https://example.com/3",
            "p_supply_shock": 0.82,
            "polarity_label": "MAUVAISE_NOUVELLE_ACHETEUR",
            "shock_category": "PENURIE_MARCHE",
        },
    ])
    m = build_monthly_press_stress(articles, start_year=2023, end_month="2025-06")
    w = m[m["mineral"] == "Tungsten"].set_index("date")
    feb = w.loc[pd.Timestamp("2025-02-01")]
    assert 1.8 <= feb["press_stress_score"] <= 4.5
    assert feb["press_available_at"] == "2025-02-04"
    assert w.loc[pd.Timestamp("2025-01-01"), "press_stress_score"] == 0.0


def test_iami_ndsi_snow_mask_blocks_winter_false_positive():
    dates = pd.date_range("2022-01-01", periods=14, freq="MS")
    bsi = [0.13, 0.14, 0.12, 0.13, 0.11, 0.12, 0.13, 0.14, 0.13, 0.12, 0.14, 0.13, -0.09, 0.14]
    # Mois 12 (janvier 2023) : chute optique BSI à -0.09 causée par la neige (NDSI/MNDWI bondit à +0.25 au lieu de -0.27)
    ndsi = [-0.27] * 12 + [0.25, -0.26]
    df = pd.DataFrame({
        "observation_date": dates,
        "bsi_bare_mineral": bsi,
        "mndwi_water_slurry": ndsi,
        "coordinate_quality": ["verified_polygon"] * 14,
        "scene_cloud_pct": [2.0] * 14,
        "valid_pixel_pct": [95.0] * 14,
    })
    res = compute_iami_series(df, "bsi_bare_mineral", higher_is_more_active=True, min_history=8)
    assert bool(res.loc[12, "snow_or_cloud_masked"]) is True
    assert pd.isna(res.loc[12, "iami_anomaly_score"])
    assert res.loc[12, "iami_data_confidence"] == 0.0
    # Le mois suivant dégagé (mois 13) retrouve une confiance et un score normaux
    assert bool(res.loc[13, "snow_or_cloud_masked"]) is False
    assert pd.notna(res.loc[13, "iami_anomaly_score"])


def test_webapp_conditional_risk_and_sensor_contribution_sum():
    from sc_sentinel.webapp_builder import (
        compute_empirical_conditional_risk,
        compute_sensor_contributions_and_dossier,
    )

    # Série synthétique avec 2 régimes : calme (livraisons stables 100t) vs alerte >=60 suivie d'une chute à 60t (-40%)
    dates = pd.date_range("2020-01-01", periods=24, freq="MS")
    risks = [15.0] * 12 + [75.0, 72.0] + [15.0] * 10
    deliv = [100.0] * 13 + [60.0, 58.0, 62.0] + [100.0] * 8
    fused = pd.DataFrame({
        "date": dates,
        "mineral": ["Magnesium"] * 24,
        "global_risk_score_100": risks,
        "eu_delivered_tonnes": deliv,
    })
    cond = compute_empirical_conditional_risk(fused)
    assert cond["buckets"]["high"]["n_obs"] == 2
    assert cond["buckets"]["high"]["prob_drop_15pct"] == 100.0
    assert cond["buckets"]["high"]["prob_drop_15pct"] > cond["buckets"]["low"]["prob_drop_15pct"]

    # Vérification décomposition du score (= 100 %) + checklist export adaptée
    row = pd.Series({
        "energy_stress_score": 1.1,
        "energy_confidence": 0.8,
        "sat_stress_score": np.nan,
        "sat_confidence": 0.0,
        "port_stress_score": 0.5,
        "press_stress_score": 3.35,
        "press_confidence": 0.85,
        "article_count": 10,
        "shock_article_count": 6,
        "dominant_shock_category": "CONTROLE_EXPORT",
        "top_headline_summary": "China expands tungsten export controls (Reuters)",
        "corroborating_sources_2m": 1,
        "global_confidence": 0.85,
        "top_provinces": "Jiangxi (47%), Hunan (22%)",
        "china_ports_used": "Xiamen+Guangzhou",
    })
    dossier = compute_sensor_contributions_and_dossier(row, "Tungsten")
    assert sum(dossier["contributions"].values()) == 100
    assert dossier["contributions"]["press_pct"] > 50
    assert "Exportation" in dossier["dominant_cause"]
    assert len(dossier["checklist"]) >= 3


def test_cart_decision_tree_separates_volume_and_price_shocks():
    from sc_sentinel.analysis.decision_tree import fit_and_validate_cart, predict_cart_row

    dates = pd.date_range("2019-01-01", periods=60, freq="MS")
    # Créer 2 régimes distincts : calme (score 18, vol 100, prix 2000) vs crise (score 78, vol 65, prix 3500)
    risks = [18.0] * 60
    vols = [100.0] * 60
    prices = [2000.0] * 60
    for start in (12, 28, 44):
        for k in range(5):
            risks[start + k] = 78.0
        for k in range(1, 7):
            if start + k < 60:
                vols[start + k] = 65.0
                prices[start + k] = 3500.0

    fused = pd.DataFrame({
        "date": dates,
        "mineral": ["Magnesium"] * 60,
        "global_risk_score_100": risks,
        "energy_stress_score": [2.4 if r > 50 else 0.3 for r in risks],
        "sat_stress_score": [2.2 if r > 50 else 0.1 for r in risks],
        "port_stress_score": [0.2] * 60,
        "press_stress_score": [0.0] * 60,
        "corroborating_sources_2m": [2 if r > 50 else 0 for r in risks],
        "eu_delivered_tonnes": vols,
    })
    price_df = pd.DataFrame({
        "date": dates,
        "mineral": ["Magnesium"] * 60,
        "eu_unit_price_eur_t": prices,
        "eu_china_share_pct": [96.0] * 60,
        "eu_extra_tonnes": vols,
    })
    res = fit_and_validate_cart(fused, price_df, max_depth=2, min_samples_leaf=8)
    assert res["status"] == "ok_cart"
    assert res["max_leaf_prob_pct"] >= 80.0
    leaf_hi, path_hi = predict_cart_row(res["tree"], {"global_risk_score_100": 80.0, "energy_stress_score": 2.5, "sat_stress_score": 2.1, "press_stress_score": 0.0})
    leaf_lo, _ = predict_cart_row(res["tree"], {"global_risk_score_100": 15.0, "energy_stress_score": 0.2, "sat_stress_score": 0.0, "press_stress_score": 0.0})
    assert leaf_hi["p_any_pct"] > leaf_lo["p_any_pct"]
    assert leaf_hi["p_vol_pct"] > 0 and leaf_hi["p_price_pct"] > 0
    assert len(path_hi) >= 2



