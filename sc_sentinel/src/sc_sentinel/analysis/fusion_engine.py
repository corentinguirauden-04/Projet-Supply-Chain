from __future__ import annotations

import math
from pathlib import Path
import numpy as np
import pandas as pd

from .regime_backtest import causal_seasonal_level_mad, _safe_write_csv

# Mapping explicite des capteurs satellitaires et ports chinois d'export par métal critique
MINERAL_SATELLITE_MAP: dict[str, tuple[str, str, str]] = {
    "Magnesium": ("landsat", "POC-CV-04", "Landsat-8/9 Thermique Fugu (ΔT fours)"),
    "Tungsten": ("sentinel2", "POC-CV-01", "Sentinel-2 L2A Sandaozhuang (BSI fosse W/Mo, masque NDSI)"),
    "Dysprosium": ("sentinel2", "POC-CV-02", "Sentinel-2 L2A Bayan Obo (BSI contexte REE, masque NDSI)"),
}

MINERAL_EXPORT_PORTS: dict[str, list[str]] = {
    "Magnesium": ["Tianjin", "Qingdao"],
    "Tungsten": ["Xiamen", "Guangzhou"],
    "Dysprosium": ["Guangzhou", "Xiamen"],
}

EU_GATEWAY_PORTS: list[str] = ["Rotterdam", "Antwerp", "Hamburg"]

# Métriques douanières aval Eurostat Comext de référence par métal (strictement AVAL : jamais injectées dans le score amont !)
EUROSTAT_PRIMARY_METRICS: dict[str, tuple[list[str], str]] = {
    "Magnesium": (
        ["EU27_import_magnesium_unwrought_998_CN8_81041100", "EU27_import_magnesium_unwrought_other_CN8_81041900"],
        "Mg brut importé UE-27 depuis Chine (CN8 810411+810419, t)",
    ),
    "Tungsten": (
        ["EU27_import_APT_tungstates_CN8_28418000", "EU27_import_tungsten_powders_CN8_81011000"],
        "APT & Poudres W importés UE-27 depuis Chine (CN8 284180+810110, t)",
    ),
    "Dysprosium": (
        ["EU27_import_REE_metals_incl_Dy_HS6_280530"],
        "Métaux de Terres Rares (incl. Dy) importés UE-27 depuis Chine (HS6 280530, t)",
    ),
}

# Table de vérité terrain des 6 crises majeures documentées (2019-2026) pour calcul de Rappel & Gain d'anticipation réel
HISTORICAL_CRISIS_CATALOG: list[dict] = [
    {
        "crisis_id": "CRISIS-MG-2021",
        "mineral": "Magnesium",
        "title": "Crise énergétique Dual-Control à Fugu / Yulin (Shaanxi)",
        "upstream_window": ("2021-09-01", "2021-11-01"),
        "downstream_window": ("2021-10-01", "2022-01-01"),
        "shock_type": "Physique (Énergie + Fours)",
    },
    {
        "crisis_id": "CRISIS-MG-2022",
        "mineral": "Magnesium",
        "title": "Contraintes énergétiques & logistiques printemps 2022 (Shaanxi/Shanxi)",
        "upstream_window": ("2022-03-01", "2022-05-01"),
        "downstream_window": ("2022-04-01", "2022-07-01"),
        "shock_type": "Physique (Énergie + Fours)",
    },
    {
        "crisis_id": "CRISIS-W-2022",
        "mineral": "Tungsten",
        "title": "Canicule & Sécheresse hydroélectrique du bassin du Yangtsé (Jiangxi/Hunan)",
        "upstream_window": ("2022-08-01", "2022-10-01"),
        "downstream_window": ("2022-08-01", "2022-12-01"),
        "shock_type": "Physique (Sécheresse % Hydro)",
    },
    {
        "crisis_id": "CRISIS-W-2025",
        "mineral": "Tungsten",
        "title": "Contrôles MOFCOM à l'exportation sur le Tungstène & l'APT (4 fév. 2025)",
        "upstream_window": ("2025-02-01", "2025-04-01"),
        "downstream_window": ("2025-02-01", "2025-06-01"),
        "shock_type": "Réglementaire (Contrôle Export)",
    },
    {
        "crisis_id": "CRISIS-DY-2025",
        "mineral": "Dysprosium",
        "title": "Licences MOFCOM sur le Dysprosium & 7 Terres Rares Lourdes (4 avr. 2025)",
        "upstream_window": ("2025-04-01", "2025-07-01"),
        "downstream_window": ("2025-05-01", "2025-09-01"),
        "shock_type": "Réglementaire (Contrôle Export)",
    },
    {
        "crisis_id": "CRISIS-W-2026",
        "mineral": "Tungsten",
        "title": "Flambée record et pénurie mondiale d'APT sous quotas chinois (2026)",
        "upstream_window": ("2026-01-01", "2026-07-01"),
        "downstream_window": ("2026-01-01", "2026-09-01"),
        "shock_type": "Réglementaire & Pénurie Marché",
    },
]


def _build_monthly_port_stress(port_monthly: pd.DataFrame) -> pd.DataFrame:
    """Calcule un score causal de baisse anormale des exports portuaires chinois (et imports UE) via PortWatch."""
    if port_monthly.empty:
        return pd.DataFrame()
    pm = port_monthly.copy()
    pm["date"] = pd.to_datetime(pm["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    pm = pm[pm["days_observed"] >= 20].copy()
    if pm.empty:
        return pd.DataFrame()

    rows = []
    for mineral, port_names in MINERAL_EXPORT_PORTS.items():
        sub = pm[(pm["role"] == "china_export") & (pm["target_name"].isin(port_names))]
        if sub.empty:
            continue
        agg = sub.groupby("date", as_index=False).agg(
            export_mt=("export_mt_sum", "sum"),
            portcalls=("portcalls_sum", "sum"),
            n_ports=("target_name", "nunique"),
            available_at=("available_at", "max"),
        )
        max_ports = int(agg["n_ports"].max())
        agg = agg[agg["n_ports"] == max_ports].sort_values("date").set_index("date")
        det_exp = causal_seasonal_level_mad(agg["export_mt"], min_seasonal_obs=5)
        det_calls = causal_seasonal_level_mad(agg["portcalls"], min_seasonal_obs=5)
        for dt in agg.index:
            z_e = det_exp.loc[dt, "z_mad"] if dt in det_exp.index else np.nan
            z_c = det_calls.loc[dt, "z_mad"] if dt in det_calls.index else np.nan
            p_stress = float(max(0.0, -z_e)) if pd.notna(z_e) else np.nan
            rows.append({
                "date": dt,
                "mineral": mineral,
                "china_ports_used": "+".join(port_names),
                "china_port_export_mt": round(float(agg.loc[dt, "export_mt"]), 1),
                "china_port_calls": int(agg.loc[dt, "portcalls"]),
                "port_export_z_mad": round(float(z_e), 2) if pd.notna(z_e) else np.nan,
                "port_calls_z_mad": round(float(z_c), 2) if pd.notna(z_c) else np.nan,
                "port_stress_score": round(p_stress, 2) if pd.notna(p_stress) else np.nan,
                "port_available_at": agg.loc[dt, "available_at"],
            })

    eu_sub = pm[(pm["role"] == "eu_import") & (pm["target_name"].isin(EU_GATEWAY_PORTS))]
    eu_agg = pd.DataFrame()
    if not eu_sub.empty:
        eu_agg = eu_sub.groupby("date", as_index=False).agg(
            eu_import_mt=("import_mt_sum", "sum"),
            eu_portcalls=("portcalls_sum", "sum"),
            n_eu_ports=("target_name", "nunique"),
        )
        eu_agg = eu_agg[eu_agg["n_eu_ports"] == int(eu_agg["n_eu_ports"].max())].sort_values("date").set_index("date")
        det_eu = causal_seasonal_level_mad(eu_agg["eu_import_mt"], min_seasonal_obs=5)
        eu_agg["eu_port_import_z_mad"] = det_eu["z_mad"]

    out = pd.DataFrame(rows)
    if not out.empty and not eu_agg.empty:
        out = out.merge(
            eu_agg[["eu_import_mt", "eu_port_import_z_mad"]].reset_index(),
            on="date",
            how="left",
        )
    return out


def _build_monthly_satellite_stress(landsat_df: pd.DataFrame, sentinel2_df: pd.DataFrame) -> pd.DataFrame:
    """Aligne les anomalies satellitaires IAMI (1-3 j de latence, masque neige NDSI actif) sur la grille mensuelle."""
    rows = []
    for mineral, (kind, site_id, label) in MINERAL_SATELLITE_MAP.items():
        src_df = landsat_df if kind == "landsat" else sentinel2_df
        if src_df.empty or "site_id" not in src_df.columns:
            continue
        sub = src_df[src_df["site_id"] == site_id].copy()
        if sub.empty:
            continue
        sub["obs_dt"] = pd.to_datetime(sub["observation_date"], errors="coerce")
        sub["date"] = sub["obs_dt"].dt.to_period("M").dt.to_timestamp()
        for dt, grp in sub.groupby("date"):
            valid_anom = grp.dropna(subset=["iami_anomaly_score"])
            if valid_anom.empty:
                best = grp.iloc[-1]
                sat_anom = np.nan
                sat_stress = np.nan
            else:
                best = valid_anom.loc[valid_anom["iami_anomaly_score"].idxmin()]
                sat_anom = float(best["iami_anomaly_score"])
                sat_stress = max(0.0, -sat_anom)
            rows.append({
                "date": dt,
                "mineral": mineral,
                "sat_sensor_label": label,
                "sat_obs_date": pd.Timestamp(best["obs_dt"]).strftime("%Y-%m-%d"),
                "sat_available_at": str(best.get("available_at", ""))[:10],
                "sat_iami_index": float(best["iami_activity_index"]) if pd.notna(best.get("iami_activity_index")) else np.nan,
                "sat_anomaly_z": round(sat_anom, 2) if pd.notna(sat_anom) else np.nan,
                "sat_stress_score": round(sat_stress, 2) if pd.notna(sat_stress) else np.nan,
                "sat_confidence": float(best.get("iami_data_confidence", 0.0)),
            })
    return pd.DataFrame(rows)


def _build_downstream_eu_deliveries(eurostat_df: pd.DataFrame) -> pd.DataFrame:
    """Prépare les quantités mensuelles réellement livrées en UE-27 (Eurostat Comext) pour validation aval."""
    if eurostat_df.empty:
        return pd.DataFrame()
    eu = eurostat_df.copy()
    eu["date"] = pd.to_datetime(eu["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    eu["value"] = pd.to_numeric(eu["value"], errors="coerce").fillna(0.0)
    max_eu_date = eu["date"].max()
    min_eu_date = eu["date"].min()
    full_idx = pd.date_range(min_eu_date, max_eu_date, freq="MS")

    rows = []
    for mineral, (metrics, unit_label) in EUROSTAT_PRIMARY_METRICS.items():
        sub = eu[eu["metric"].isin(metrics)]
        if sub.empty:
            continue
        # Si Eurostat omet un mois au milieu de la période couverte (ex. 2026-02 APT = 0 kg dédouané), c'est 0.0 tonne !
        monthly_sum = sub.groupby("date")["value"].sum().reindex(full_idx, fill_value=0.0)
        det_eu = causal_seasonal_level_mad(monthly_sum, min_seasonal_obs=6)
        for dt in full_idx:
            z_val = det_eu.loc[dt, "z_mad"] if dt in det_eu.index else np.nan
            exp_val = det_eu.loc[dt, "seasonal_expected"] if dt in det_eu.index else np.nan
            avail_dt = (dt + pd.offsets.MonthEnd(0) + pd.Timedelta(days=45)).strftime("%Y-%m-%d")
            rows.append({
                "date": dt,
                "mineral": mineral,
                "eu_delivered_tonnes": round(float(monthly_sum.loc[dt]), 2),
                "eu_seasonal_expected_tonnes": round(float(exp_val), 2) if pd.notna(exp_val) else np.nan,
                "eu_delivered_z_mad": round(float(z_val), 2) if pd.notna(z_val) else np.nan,
                "eu_delivered_label": unit_label,
                "eurostat_available_at": avail_dt,
            })
    return pd.DataFrame(rows)


def _evaluate_ground_truth_crises(result_df: pd.DataFrame) -> list[dict]:
    """Évalue formellement le Rappel et le Gain d'Anticipation (en jours réels) sur le catalogue de crises."""
    eval_rows = []
    for ev in HISTORICAL_CRISIS_CATALOG:
        m = ev["mineral"]
        u_start, u_end = pd.Timestamp(ev["upstream_window"][0]), pd.Timestamp(ev["upstream_window"][1])
        d_start, d_end = pd.Timestamp(ev["downstream_window"][0]), pd.Timestamp(ev["downstream_window"][1])
        sub_u = result_df[(result_df["mineral"] == m) & (result_df["date"] >= u_start) & (result_df["date"] <= u_end)].sort_values("date")
        sub_d = result_df[(result_df["mineral"] == m) & (result_df["date"] >= d_start) & (result_df["date"] <= d_end)].sort_values("date")
        if sub_u.empty:
            continue

        alerts_u = sub_u[sub_u["alert_level"].isin(["ELEVE_CORROBORE", "PRE_ALERTE_MONOSOURCE"])]
        corrob_u = sub_u[sub_u["alert_level"] == "ELEVE_CORROBORE"]
        detected = not alerts_u.empty
        corroborated = not corrob_u.empty

        first_alert_dt = None
        trigger_source = "Non détecté"
        if detected:
            r0 = alerts_u.iloc[0]
            cand_dates: list[tuple[pd.Timestamp, str]] = []
            if int(r0.get("sat_alert", 0)) == 1 and str(r0.get("sat_available_at", ""))[:4].isdigit():
                cand_dates.append((pd.Timestamp(str(r0["sat_available_at"])[:10]), "Satellite IAMI"))
            if int(r0.get("press_alert", 0)) == 1 and str(r0.get("press_available_at", ""))[:4].isdigit():
                cand_dates.append((pd.Timestamp(str(r0["press_available_at"])[:10]), "Presse Google News NLP"))
            if int(r0.get("energy_alert", 0)) == 1 and pd.notna(r0.get("ember_available_at")):
                cand_dates.append((pd.Timestamp(str(r0["ember_available_at"])[:10]), "Énergie Ember"))
            if int(r0.get("port_alert", 0)) == 1 and pd.notna(r0.get("port_available_at")):
                cand_dates.append((pd.Timestamp(str(r0["port_available_at"])[:10]), "Ports PortWatch"))
            if cand_dates:
                cand_dates.sort(key=lambda x: x[0])
                first_alert_dt, trigger_source = cand_dates[0]

        trough_month = ""
        trough_tonnes = np.nan
        drop_pct = np.nan
        eurostat_pub_dt = None
        lead_days_vs_eurostat = None
        valid_d = sub_d.dropna(subset=["eu_delivered_tonnes"]) if "eu_delivered_tonnes" in sub_d.columns else pd.DataFrame()
        if not valid_d.empty:
            trough_row = valid_d.loc[valid_d["eu_delivered_tonnes"].idxmin()]
            trough_month = str(trough_row["date"])[:7]
            trough_tonnes = float(trough_row["eu_delivered_tonnes"])
            exp_t = trough_row.get("eu_seasonal_expected_tonnes")
            if pd.notna(exp_t) and float(exp_t) > 0:
                drop_pct = round(100.0 * (trough_tonnes - float(exp_t)) / float(exp_t), 1)
            eurostat_pub_dt = pd.Timestamp(str(trough_row["eurostat_available_at"])[:10])
            if first_alert_dt is not None:
                lead_days_vs_eurostat = int((eurostat_pub_dt - first_alert_dt).days)

        eval_rows.append({
            "crisis_id": ev["crisis_id"],
            "mineral": m,
            "title": ev["title"],
            "shock_type": ev["shock_type"],
            "detected_any": bool(detected),
            "detected_corroborated": bool(corroborated),
            "peak_risk_score": round(float(sub_u["global_risk_score_100"].max()), 1),
            "first_alert_available_at": first_alert_dt.strftime("%Y-%m-%d") if first_alert_dt is not None else "—",
            "fastest_sensor": trigger_source,
            "eu_trough_month": trough_month,
            "eu_trough_tonnes": trough_tonnes,
            "eu_drop_vs_seasonal_pct": drop_pct,
            "eurostat_pub_date": eurostat_pub_dt.strftime("%Y-%m-%d") if eurostat_pub_dt is not None else "—",
            "lead_days_vs_eurostat": lead_days_vs_eurostat,
        })
    return eval_rows


def compute_multisource_fusion(
    root: str | Path = ".",
    energy_threshold: float = 1.8,
    sat_threshold: float = 1.8,
    port_threshold: float = 1.8,
    press_threshold: float = 1.8,
) -> dict:
    """Moteur de fusion et corroboration à 4 sources indépendantes SC Sentinel :
    1. Énergie (Ember 31 provinces)
    2. Satellite (Planetary Computer Landsat Thermique / Sentinel-2 L2A avec masque neige NDSI)
    3. Ports (IMF PortWatch trafic AIS export Chine)
    4. Presse & Réglementation (Google News RSS + Classifieur NLP supervisé F1=0.90)

    Les importations douanières UE-27 (Eurostat Comext) sont jointes UNIQUEMENT comme vérité aval de validation.
    """
    root = Path(root)
    energy_path = root / "reports/exp1_upstream_energy_regimes_REAL.csv"
    landsat_path = root / "data/processed/poc_cv_landsat_thermal_iami_REAL.csv"
    s2_path = root / "data/processed/poc_cv_sentinel2_optical_iami_REAL.csv"
    ports_path = root / "data/processed/portwatch_monthly_activity_REAL.csv"
    press_path = root / "data/processed/press_monthly_stress_REAL.csv"
    eurostat_path = root / "data/processed/eurostat_eu27_imports_from_china.csv"

    if not energy_path.exists():
        raise FileNotFoundError(f"Exécuter `backtest` d'abord : {energy_path} absent.")

    energy = pd.read_csv(energy_path, parse_dates=["date"])
    energy = energy[energy["date"] >= "2019-01-01"].copy()
    landsat = pd.read_csv(landsat_path) if landsat_path.exists() else pd.DataFrame()
    s2 = pd.read_csv(s2_path) if s2_path.exists() else pd.DataFrame()
    ports_m = pd.read_csv(ports_path) if ports_path.exists() else pd.DataFrame()
    press_m = pd.read_csv(press_path, parse_dates=["date"]) if press_path.exists() else pd.DataFrame()
    eurostat_df = pd.read_csv(eurostat_path) if eurostat_path.exists() else pd.DataFrame()

    sat_df = _build_monthly_satellite_stress(landsat, s2)
    port_df = _build_monthly_port_stress(ports_m)
    eu_deliv_df = _build_downstream_eu_deliveries(eurostat_df)

    fused = energy[[
        "date", "mineral", "top_provinces", "z_total_yoy", "z_hydro_share_yoy",
        "grid_stress_score", "ember_available_at",
    ]].copy()
    fused["energy_stress_score"] = fused["grid_stress_score"].clip(lower=0.0)
    fused["energy_confidence"] = 0.80

    if not sat_df.empty:
        fused = fused.merge(sat_df, on=["date", "mineral"], how="left")
    else:
        for c in ("sat_sensor_label", "sat_obs_date", "sat_available_at", "sat_iami_index", "sat_anomaly_z", "sat_stress_score", "sat_confidence"):
            fused[c] = np.nan

    if not port_df.empty:
        fused = fused.merge(port_df, on=["date", "mineral"], how="left")
    else:
        for c in ("china_ports_used", "china_port_export_mt", "china_port_calls", "port_export_z_mad", "port_calls_z_mad", "port_stress_score", "port_available_at", "eu_import_mt", "eu_port_import_z_mad"):
            fused[c] = np.nan

    press_cols = [
        "article_count", "shock_article_count", "press_z_mad", "press_stress_score",
        "press_confidence", "dominant_shock_category", "top_headline_summary",
        "top_headlines_json", "press_available_at",
    ]
    if not press_m.empty:
        keep_p = ["date", "mineral"] + [c for c in press_cols if c in press_m.columns]
        fused = fused.merge(press_m[keep_p], on=["date", "mineral"], how="left")
    else:
        for c in press_cols:
            fused[c] = np.nan

    if not eu_deliv_df.empty:
        fused = fused.merge(eu_deliv_df, on=["date", "mineral"], how="left")
    else:
        for c in ("eu_delivered_tonnes", "eu_seasonal_expected_tonnes", "eu_delivered_z_mad", "eu_delivered_label", "eurostat_available_at"):
            fused[c] = np.nan

    fused = fused.sort_values(["mineral", "date"]).reset_index(drop=True)

    out_rows = []
    for mineral, grp in fused.groupby("mineral", sort=False):
        grp = grp.sort_values("date").reset_index(drop=True)
        en_trig = (grp["energy_stress_score"].fillna(0.0) >= energy_threshold).astype(int)
        sat_trig = (grp["sat_stress_score"].fillna(0.0) >= sat_threshold).astype(int)
        port_trig = (grp["port_stress_score"].fillna(0.0) >= port_threshold).astype(int)
        press_trig = (grp["press_stress_score"].fillna(0.0) >= press_threshold).astype(int)

        # Fenêtre causale de 2 mois [t-1, t] sur les 4 capteurs amont indépendants
        en_win = en_trig.rolling(2, min_periods=1).max().astype(int)
        sat_win = sat_trig.rolling(2, min_periods=1).max().astype(int)
        port_win = port_trig.rolling(2, min_periods=1).max().astype(int)
        press_win = press_trig.rolling(2, min_periods=1).max().astype(int)

        for idx, row in grp.iterrows():
            modalities = []
            if pd.notna(row["energy_stress_score"]):
                modalities.append(("Énergie Ember", float(row["energy_stress_score"]), float(row["energy_confidence"]), 1.0))
            if pd.notna(row["sat_stress_score"]) and float(row.get("sat_confidence") or 0.0) > 0:
                modalities.append(("Satellite IAMI", float(row["sat_stress_score"]), float(row["sat_confidence"]), 1.15))
            if pd.notna(row["port_stress_score"]):
                modalities.append(("Ports PortWatch", float(row["port_stress_score"]), 0.65, 0.85))
            if pd.notna(row.get("press_stress_score")) and float(row.get("article_count") or 0) > 0:
                modalities.append(("Presse NLP", float(row["press_stress_score"]), float(row.get("press_confidence") or 0.60), 0.95))

            num = sum(w * c * s for _, s, c, w in modalities)
            den = sum(w * c for _, _, c, w in modalities)
            latent_z = (num / den) if den > 0 else 0.0
            n_avail = len(modalities)

            n_instant = int(en_trig.iloc[idx] + sat_trig.iloc[idx] + port_trig.iloc[idx] + press_trig.iloc[idx])
            n_corrob = int(en_win.iloc[idx] + sat_win.iloc[idx] + port_win.iloc[idx] + press_win.iloc[idx]) if n_instant >= 1 else 0

            # Si un contrôle officiel à l'exportation est annoncé dans la presse (CONTROLE_EXPORT, >= 4 articles de choc),
            # le stress réglementaire pur ne doit pas être dilué par l'électricité normale des mines intérieures.
            is_major_export_curb = (
                int(press_trig.iloc[idx]) == 1
                and str(row.get("dominant_shock_category", "")) == "CONTROLE_EXPORT"
                and int(row.get("shock_article_count") or 0) >= 4
            )
            if is_major_export_curb:
                latent_z = max(latent_z, 0.75 * float(row["press_stress_score"]))

            effective_z = latent_z + (0.65 if n_corrob >= 2 else (0.35 if is_major_export_curb else 0.0))
            risk_score = round(100.0 * (1.0 - math.exp(-0.55 * max(0.0, effective_z))), 1)

            # Confiance globale (agrégation probabiliste Noisy-OR en corroboration)
            if n_corrob >= 2:
                corrob_confs = []
                if en_win.iloc[idx]:
                    c_en = float(row["energy_confidence"]) if en_trig.iloc[idx] else float(grp.iloc[idx - 1]["energy_confidence"])
                    corrob_confs.append(c_en)
                if sat_win.iloc[idx]:
                    c_sat = float(row.get("sat_confidence") or 0.0) if sat_trig.iloc[idx] else float(grp.iloc[idx - 1].get("sat_confidence") or 0.0)
                    if c_sat > 0:
                        corrob_confs.append(c_sat)
                if port_win.iloc[idx]:
                    corrob_confs.append(0.65)
                if press_win.iloc[idx]:
                    c_pr = float(row.get("press_confidence") or 0.70) if press_trig.iloc[idx] else float(grp.iloc[idx - 1].get("press_confidence") or 0.70)
                    corrob_confs.append(c_pr)
                noisy_or = 1.0 - float(np.prod([1.0 - min(0.99, max(0.0, c)) for c in corrob_confs])) if corrob_confs else 0.0
                global_conf = round(min(0.95, noisy_or), 3)
            elif n_instant == 1:
                if en_trig.iloc[idx]:
                    global_conf = round(float(row["energy_confidence"]), 3)
                elif sat_trig.iloc[idx]:
                    global_conf = round(float(row.get("sat_confidence") or 0.0), 3)
                elif press_trig.iloc[idx]:
                    global_conf = round(float(row.get("press_confidence") or 0.70), 3)
                else:
                    global_conf = 0.65
            else:
                global_conf = round(float(max(c for _, _, c, _ in modalities)), 3) if modalities else 0.0

            if n_corrob >= 2:
                alert_level = "ELEVE_CORROBORE"
            elif n_instant >= 1:
                alert_level = "PRE_ALERTE_MONOSOURCE"
            elif risk_score >= 45.0:
                alert_level = "VIGILANCE"
            else:
                alert_level = "CALME"

            evidence_parts = []
            if en_win.iloc[idx] and n_instant >= 1:
                ref_r = row if en_trig.iloc[idx] else grp.iloc[idx - 1]
                tag = "" if en_trig.iloc[idx] else " (t-1)"
                evidence_parts.append(f"Ember GridStress={ref_r['energy_stress_score']:.2f}{tag}")
            if sat_win.iloc[idx] and n_instant >= 1:
                ref_r = row if sat_trig.iloc[idx] else grp.iloc[idx - 1]
                if pd.notna(ref_r.get("sat_anomaly_z")):
                    evidence_parts.append(f"Satellite IAMI Z={ref_r['sat_anomaly_z']:+.2f} ({ref_r['sat_obs_date']})")
            if port_win.iloc[idx] and n_instant >= 1:
                ref_r = row if port_trig.iloc[idx] else grp.iloc[idx - 1]
                if pd.notna(ref_r.get("port_export_z_mad")):
                    tag = "" if port_trig.iloc[idx] else " (t-1)"
                    evidence_parts.append(f"PortWatch {ref_r['china_ports_used']} Z={ref_r['port_export_z_mad']:+.2f}{tag}")
            if press_win.iloc[idx] and n_instant >= 1:
                ref_r = row if press_trig.iloc[idx] else grp.iloc[idx - 1]
                if pd.notna(ref_r.get("press_stress_score")):
                    hl = str(ref_r.get("top_headline_summary") or "")[:55]
                    evidence_parts.append(f"Presse NLP Stress={ref_r['press_stress_score']:.2f} [{ref_r.get('dominant_shock_category', '')}: {hl}...]")
            evidence_txt = " + ".join(evidence_parts) if evidence_parts else "Aucune anomalie critique active"

            rec = row.to_dict()
            rec.update({
                "modalities_available": n_avail,
                "energy_alert": int(en_trig.iloc[idx]),
                "sat_alert": int(sat_trig.iloc[idx]),
                "port_alert": int(port_trig.iloc[idx]),
                "press_alert": int(press_trig.iloc[idx]),
                "corroborating_sources_2m": n_corrob,
                "latent_stress_z": round(latent_z, 2),
                "global_risk_score_100": risk_score,
                "global_confidence": global_conf,
                "alert_level": alert_level,
                "evidence_trail": evidence_txt,
            })
            out_rows.append(rec)

    result_df = pd.DataFrame(out_rows)
    (root / "reports").mkdir(parents=True, exist_ok=True)
    fused_csv = _safe_write_csv(result_df, root / "reports/sc_sentinel_fusion_timeseries_REAL.csv")

    crisis_eval = _evaluate_ground_truth_crises(result_df)
    n_crises = len(crisis_eval)
    n_detected = sum(1 for e in crisis_eval if e["detected_any"])
    n_corrob_crises = sum(1 for e in crisis_eval if e["detected_corroborated"])
    leads = [e["lead_days_vs_eurostat"] for e in crisis_eval if e["lead_days_vs_eurostat"] is not None]

    corrob_stats = {}
    for mineral, grp in result_df.groupby("mineral"):
        n_tot = len(grp)
        any_single = int(((grp["energy_alert"] + grp["sat_alert"] + grp["port_alert"] + grp["press_alert"]) >= 1).sum())
        corroborated = int((grp["corroborating_sources_2m"] >= 2).sum())
        reduction_pct = round(100.0 * (1.0 - corroborated / max(1, any_single)), 1)
        latest = grp.sort_values("date").iloc[-1]
        corrob_stats[mineral] = {
            "months_evaluated": n_tot,
            "single_source_alert_months": any_single,
            "single_source_alarm_rate_pct": round(100.0 * any_single / max(1, n_tot), 1),
            "corroborated_2plus_months": corroborated,
            "corroborated_alarm_rate_pct": round(100.0 * corroborated / max(1, n_tot), 1),
            "alert_volume_reduction_pct": reduction_pct,
            "false_alarm_noise_reduction_pct": reduction_pct,  # Alias de rétrocompatibilité
            "latest_month": str(latest["date"])[:7],
            "latest_risk_score": float(latest["global_risk_score_100"]),
            "latest_alert_level": str(latest["alert_level"]),
            "latest_confidence": float(latest["global_confidence"]),
            "latest_evidence": str(latest["evidence_trail"]),
        }

    md = [
        "# Supply Chain Sentinel — Briefing Multi-Sources à 4 Capteurs & Vérité Terrain (2019–2026)",
        "",
        "> **4 Sources amont indépendantes (100 % open data gratuit) :** (1) Énergie Ember (31 provinces), (2) Satellite Planetary Computer IAMI (Landsat Thermique + Sentinel-2 L2A avec masque neige `NDSI`), (3) Ports IMF PortWatch (AIS journalier), (4) Presse Google News RSS + Classifieur NLP supervisé (`F1 = 0.90`).",
        "> **Vérité aval douanière :** Importations mensuelles UE-27 Eurostat Comext (`CN8 810411/19`, `284180/810110`, `HS6 280530`).",
        "",
        "## 1. Réduction de la fatigue d'alarme (volume brut d'alertes sur 94 mois)",
        "",
        "| Métal critique | Mois évalués | Mois avec >= 1 capteur actif | Mois corroborés (>= 2/4 capteurs) | Réduction du volume d'alertes | Statut actuel (Oct. 2026) | Score Risque /100 | Confiance |",
        "|---|---:|---:|---:|---:|---|---:|---:|",
    ]
    for m, st in corrob_stats.items():
        md.append(
            f"| **{m}** | {st['months_evaluated']} | {st['single_source_alert_months']} ({st['single_source_alarm_rate_pct']}%) | "
            f"**{st['corroborated_2plus_months']} ({st['corroborated_alarm_rate_pct']}%)** | **-{st['alert_volume_reduction_pct']}%** | "
            f"{st['latest_alert_level']} | **{st['latest_risk_score']:.1f}** | {st['latest_confidence']:.2f} |"
        )

    if crisis_eval:
        mean_lead = round(float(np.mean(leads)), 1) if leads else 0.0
        md += [
            "",
            f"## 2. Validation sur Vérité Terrain Historique : Rappel = {n_detected}/{n_crises} crises ({100.0*n_detected/max(1,n_crises):.0f}%), Gain moyen = +{mean_lead} jours avant Eurostat",
            "",
            "| Crise historique | Métal | Type | Détectée ? | 1er capteur déclenchant (dispo réelle) | Creux livraisons UE (Eurostat) | Gain d'anticipation vs Eurostat |",
            "|---|---|---|---|---|---|---:|",
        ]
        for ev in crisis_eval:
            det_badge = "OUI (Corroborée)" if ev["detected_corroborated"] else ("OUI (Pré-alerte 1/4)" if ev["detected_any"] else "NON")
            drop_str = f"{ev['eu_trough_month']} ({ev['eu_trough_tonnes']:.1f} t, {ev['eu_drop_vs_seasonal_pct']:+.0f}%)" if pd.notna(ev["eu_drop_vs_seasonal_pct"]) else f"{ev['eu_trough_month']}"
            lead_str = f"**+{ev['lead_days_vs_eurostat']} j**" if ev["lead_days_vs_eurostat"] is not None else "—"
            md.append(
                f"| {ev['title']} | **{ev['mineral']}** | {ev['shock_type']} | **{det_badge}** | "
                f"{ev['fastest_sensor']} (`{ev['first_alert_available_at']}`) | {drop_str} | {lead_str} |"
            )

    md += ["", "## 3. Épisodes corroborés (>= 2 capteurs sur 4) et alertes d'embargo export", ""]
    top_corrob = result_df[
        (result_df["corroborating_sources_2m"] >= 2)
        | ((result_df["press_alert"] == 1) & (result_df["dominant_shock_category"] == "CONTROLE_EXPORT"))
    ].sort_values(["mineral", "date"])
    if top_corrob.empty:
        md.append("Aucun épisode corroboré au-dessus des seuils actuels.")
    else:
        md += ["| Date | Métal | Niveau | Score Risque /100 | Confiance | Preuves traçables |", "|---|---|---|---:|---:|---|"]
        for r in top_corrob.itertuples(index=False):
            md.append(f"| {str(r.date)[:7]} | {r.mineral} | `{r.alert_level}` | **{r.global_risk_score_100:.1f}** | {r.global_confidence:.2f} | {r.evidence_trail} |")

    briefing_md = root / "reports/sc_sentinel_live_briefing_REAL.md"
    briefing_md.write_text("\n".join(md), encoding="utf-8")

    return {
        "status": "ok_multisource_fusion_4sensors",
        "fusion_rows": len(result_df),
        "ground_truth_recall": f"{n_detected}/{n_crises}",
        "ground_truth_corroborated": f"{n_corrob_crises}/{n_crises}",
        "mean_lead_days_vs_eurostat": round(float(np.mean(leads)), 1) if leads else None,
        "corroboration_summary": corrob_stats,
        "crisis_validation": crisis_eval,
        "outputs": {
            "fusion_csv": str(fused_csv),
            "briefing_md": str(briefing_md),
        },
    }
