from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

from .analysis.regime_backtest import causal_yoy_mad_cusum, causal_seasonal_level_mad
from .analysis.fusion_engine import MINERAL_EXPORT_PORTS, _evaluate_ground_truth_crises
from .analysis.decision_tree import (
    load_eurostat_prices_and_china_share,
    fit_and_validate_cart,
    predict_cart_row,
)
from .sources.ember import normalize_ember_csv
from .facilities import infer_grid_operator, classify_coordinate_quality, _classify_site_role
from .pipeline import prepare_facilities


PORT_COORDS: dict[str, tuple[float, float, str]] = {
    "Tianjin": (38.99, 117.71, "Port export Chine (Mg Nord)"),
    "Qingdao": (36.07, 120.32, "Port export Chine (Mg/Minéraux)"),
    "Xiamen": (24.48, 118.08, "Port export Chine (APT Tungstène / Fujian)"),
    "Guangzhou": (22.75, 113.60, "Port export Chine (W & Dysprosium Sud)"),
    "Rotterdam": (51.95, 4.14, "Hub import UE #1 (Pays-Bas)"),
    "Antwerp": (51.26, 4.40, "Hub import UE #2 (Belgique)"),
    "Hamburg": (53.54, 9.98, "Hub import UE #3 (Allemagne)"),
}

CRISIS_SHORTCUTS: list[dict] = [
    {
        "id": "mg_2021_09",
        "mineral": "Magnesium",
        "month": "2021-09",
        "badge": "Crise Fugu 09/2021",
        "title": "Sept.–Déc. 2021 : Arrêt Dual-Control à Fugu → Prix UE ×2,8 (5 991 €/t)",
        "summary": "Landsat-8 détecte le refroidissement brutal des fours de Fugu (-2.78σ dès le 28/09), corroboré par l'électricité du Shaanxi (Ember) puis Politico/UE en octobre. Les prix douaniers UE explosent de 2 143 €/t à 5 991 €/t (+180 %) et les livraisons chutent à 8 955 t (+75 j d'avance).",
    },
    {
        "id": "w_2022_08",
        "mineral": "Tungsten",
        "month": "2022-08",
        "badge": "Sécheresse Yangtsé 08/2022",
        "title": "Août 2022 : Canicule & Effondrement Hydroélectrique (Jiangxi / Hunan)",
        "summary": "La production électrique totale bat des records (climatisation), mais le détecteur saisonnier % Hydro capte l'assèchement du Yangtsé (-2.56σ). Les livraisons d'APT/poudres chinoises en UE tombent à 0,1 t en août.",
    },
    {
        "id": "dy_2024_06",
        "mineral": "Dysprosium",
        "month": "2024-06",
        "badge": "Conflit Kachin/Sud 06/2024",
        "title": "Mai–Juin 2024 : Tensions minières Kachin (Myanmar) & Réseau Sud Chine",
        "summary": "Corroboration entre les perturbations d'extraction d'argiles ioniques lourdes à la frontière birmane (Presse NLP) et la tension électrique sur les provinces de séparation du Sud.",
    },
    {
        "id": "w_2025_02",
        "mineral": "Tungsten",
        "month": "2025-02",
        "badge": "Embargo Export W 02/2025",
        "title": "4 Février 2025 : Contrôles MOFCOM sur les exportations de Tungstène & APT",
        "summary": "Choc réglementaire pur capté le jour même (04/02/2025) par le capteur Presse NLP (Stress=3.35, Reuters). Les importations UE d'APT chutent de -48 % dès février (+69 j d'avance sur Eurostat), amorçant la flambée historique des prix 2026.",
    },
    {
        "id": "dy_2025_04",
        "mineral": "Dysprosium",
        "month": "2025-04",
        "badge": "Licences Export Dy 04/2025",
        "title": "4 Avril 2025 : Licences MOFCOM sur le Dysprosium & 7 Terres Rares Lourdes",
        "summary": "Capté dès le 04/04/2025 par Google News NLP (Reuters). Après le transit maritime, les importations UE de métaux de terres rares s'effondrent à 4,2 t (-86 %) en août 2025 et le prix unitaire bondit à 271 508 €/t (+194 j d'avance !).",
    },
    {
        "id": "w_2026_01",
        "mineral": "Tungsten",
        "month": "2026-01",
        "badge": "Pénurie Record APT 01/2026",
        "title": "Janv.–Juin 2026 : Arrêt total APT (0 t en fév.) & Prix record 224 265 €/t",
        "summary": "Corroboration Énergie + Presse NLP (note 82.4/100, confiance 0.95) tandis que le masque NDSI bloque le faux positif neige sur Sandaozhuang. En février 2026, 0,0 t d'APT chinois passe la douane UE et le prix unitaire atteint 224 265 €/t en juin (+616 % vs janv. 2025 !).",
    },
    {
        "id": "live_2026_10",
        "mineral": "ALL",
        "month": "2026-10",
        "badge": "État Actuel (Oct. 2026)",
        "title": "Octobre 2026 : Vue mondiale actuelle (162 sites : 97 Chine + 65 Hors-Chine)",
        "summary": "Situation consolidée la plus récente sur les 3 filières : retour au calme relatif sur le Magnésium (19.4/100) et le Dysprosium (28.1/100), vigilance persistante sur le Tungstène (37.2/100) avec des prix européens restant > 100 000 €/t.",
    },
]

CHINA_PROVINCE_TOKENS: dict[str, str] = {
    "jiangxi": "Jiangxi", "hunan": "Hunan", "fujian": "Fujian", "henan": "Henan",
    "guangdong": "Guangdong", "guangxi": "Guangxi", "shaanxi": "Shaanxi", "shanxi": "Shanxi",
    "anhui": "Anhui", "jiangsu": "Jiangsu", "yunnan": "Yunnan", "jilin": "Jilin",
    "xinjiang": "Xinjiang", "guizhou": "Guizhou", "qinghai": "Qinghai", "ningxia": "Ningxia",
    "inner mongolia": "Inner Mongolia", "baotou": "Inner Mongolia", "nei mongol": "Inner Mongolia",
    "sichuan": "Sichuan", "shandong": "Shandong", "gansu": "Gansu", "hebei": "Hebei",
    "liaoning": "Liaoning", "zhejiang": "Zhejiang", "hubei": "Hubei", "chongqing": "Chongqing",
    "beijing": "Beijing", "shanghai": "Shanghai", "tianjin": "Tianjin",
}


def _extract_china_province(location_text: str) -> str:
    low = str(location_text or "").lower()
    for tok, canon in CHINA_PROVINCE_TOKENS.items():
        if tok in low:
            return canon
    if "," in str(location_text or ""):
        return str(location_text).split(",")[-1].strip()
    return "China (other)"


def load_global_facilities_162(root: Path) -> pd.DataFrame:
    """Charge l'inventaire complet des 159 sites mondiaux (`critical_mineral_facilities.xlsx`)
    + les 3 mines pilotes USGS chinoises de Tungstène = ~162 sites mondiaux sans doublons."""
    root = Path(root).resolve()
    excel_candidates = [
        root.parent / "critical_mineral_facilities.xlsx",
        root / "critical_mineral_facilities.xlsx",
        root / "data/raw/critical_mineral_facilities.xlsx",
    ]
    excel_path = next((p for p in excel_candidates if p.exists()), None)

    chunks = []
    if excel_path is not None:
        raw_xl = pd.read_excel(excel_path, sheet_name="Facilities")
        df_xl = raw_xl.rename(columns={
            "id": "facility_id",
            "facility": "facility_name",
            "location": "location_text",
            "stage": "facility_stage",
        }).copy()
        df_xl["latitude"] = pd.to_numeric(df_xl["latitude"], errors="coerce")
        df_xl["longitude"] = pd.to_numeric(df_xl["longitude"], errors="coerce")
        df_xl = df_xl.dropna(subset=["latitude", "longitude"]).copy()
        df_xl["country"] = df_xl["country"].fillna("").astype(str).str.strip()
        df_xl["is_china"] = df_xl["country"].str.lower().isin(["china", "chn", "prc"])
        df_xl["province"] = [
            _extract_china_province(loc) if is_cn else ctry
            for loc, is_cn, ctry in zip(df_xl["location_text"], df_xl["is_china"], df_xl["country"])
        ]
        chunks.append(df_xl)

    # Ajouter aussi les mines pilotes USGS (3 mines chinoises non présentes sous ces IDs dans l'Excel)
    cn_base = prepare_facilities(root, include_magnesium=True, include_dysprosium=True)
    cn_base["is_china"] = True
    chunks.append(cn_base)

    df = pd.concat(chunks, ignore_index=True, sort=False)
    df = df.drop_duplicates(subset=["facility_id"], keep="first").copy()
    for col in ("facility_name", "mineral", "country", "province", "location_text", "facility_stage", "product", "status", "source_url", "coordinate_precision", "notes"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str).str.strip()

    df["site_role"] = df["facility_stage"].apply(_classify_site_role)
    df["coordinate_quality"] = df["coordinate_precision"].apply(classify_coordinate_quality)
    df["grid_operator"] = [
        infer_grid_operator(prov, ctry) if bool(is_cn) else f"GRID_{ctry.upper()[:6]}"
        for prov, ctry, is_cn in zip(df["province"], df["country"], df["is_china"])
    ]
    coord_key = df["latitude"].round(4).astype(str) + "," + df["longitude"].round(4).astype(str)
    df["shared_centroid_count"] = coord_key.map(coord_key.value_counts()).astype(int)

    out_csv = root / "data/processed/global_critical_mineral_facilities_all.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df.sort_values(["mineral", "is_china", "country", "facility_name"], ascending=[True, False, True, True]).reset_index(drop=True)


def compute_empirical_conditional_risk(fused: pd.DataFrame) -> dict:
    """Calcule la fréquence empirique de baisse volume >= 15 % par tranche de note (rétrocompatibilité v2)."""
    rows = []
    for mineral, g in fused.groupby("mineral"):
        g = g.sort_values("date").reset_index(drop=True)
        for i in range(6, len(g) - 3):
            past6 = g.iloc[i - 6 : i]["eu_delivered_tonnes"].dropna()
            fut3 = g.iloc[i + 1 : i + 4]["eu_delivered_tonnes"].dropna()
            if len(past6) < 4 or len(fut3) < 2:
                continue
            base_m = float(past6.mean())
            fut_m = float(fut3.mean())
            if base_m <= 0:
                continue
            rel_chg = (fut_m - base_m) / base_m
            score = float(g.loc[i, "global_risk_score_100"])
            bucket = "high" if score >= 60.0 else ("medium" if score >= 35.0 else "low")
            rows.append({"mineral": str(mineral), "bucket": bucket, "rel_chg": rel_chg, "drop_15": bool(rel_chg <= -0.15)})

    ev = pd.DataFrame(rows)
    labels = {"low": ("Faible (< 35)", "Zone calme"), "medium": ("Modéré (35 – 59)", "Zone de vigilance"), "high": ("Élevé (>= 60)", "Zone d'alerte")}
    buckets_out: dict[str, dict] = {}
    base_prob = 0.30
    for key in ("low", "medium", "high"):
        sub = ev[ev["bucket"] == key] if not ev.empty else pd.DataFrame()
        n = int(len(sub))
        k = int(sub["drop_15"].sum()) if n > 0 else 0
        prob = round(100.0 * k / n, 1) if n > 0 else 0.0
        med_chg = round(100.0 * float(sub["rel_chg"].median()), 1) if n > 0 else 0.0
        if key == "low" and n > 0:
            base_prob = max(0.01, k / n)
        buckets_out[key] = {
            "key": key, "label": labels[key][0], "zone_name": labels[key][1],
            "k_drops": k, "n_obs": n, "prob_drop_15pct": prob,
            "relative_risk_vs_low": round((k / n) / base_prob, 2) if n > 0 else 1.0,
            "median_eu_change_pct": med_chg,
        }
    return {
        "definition": "Contraction >= 15 % du volume moyen livré en UE-27 sur [t+1..t+3] vs [t-6..t-1].",
        "total_eval_months": int(len(ev)),
        "buckets": buckets_out,
    }


def compute_sensor_contributions_and_dossier(row: pd.Series, mineral: str) -> dict:
    """Décomposition en % de la note de risque au mois t + Dossier d'Enquête métier."""
    en_s = float(row["energy_stress_score"]) if pd.notna(row.get("energy_stress_score")) else 0.0
    en_c = float(row["energy_confidence"]) if pd.notna(row.get("energy_confidence")) else 0.80
    sat_s = float(row["sat_stress_score"]) if pd.notna(row.get("sat_stress_score")) else 0.0
    sat_c = float(row["sat_confidence"]) if pd.notna(row.get("sat_confidence")) else 0.0
    port_s = float(row["port_stress_score"]) if pd.notna(row.get("port_stress_score")) else 0.0
    port_c = 0.65 if pd.notna(row.get("port_stress_score")) else 0.0
    pr_s = float(row["press_stress_score"]) if pd.notna(row.get("press_stress_score")) else 0.0
    pr_c = float(row["press_confidence"]) if (pd.notna(row.get("press_stress_score")) and float(row.get("article_count") or 0) > 0) else 0.0
    n_corrob = int(row.get("corroborating_sources_2m") or 0)

    raw_en = 1.0 * en_c * en_s
    raw_sat = 1.15 * sat_c * sat_s
    raw_port = 0.85 * port_c * port_s
    raw_pr = 0.95 * pr_c * pr_s
    den_mod = (1.0 * en_c if pd.notna(row.get("energy_stress_score")) else 0.0) + (1.15 * sat_c if sat_c > 0 else 0.0) + (0.85 * port_c if port_c > 0 else 0.0) + (0.95 * pr_c if pr_c > 0 else 0.0)
    raw_corrob = (0.65 * max(den_mod, 1.0)) if n_corrob >= 2 else 0.0

    dom_cat = str(row.get("dominant_shock_category") or "")
    n_shocks = int(row.get("shock_article_count") or 0)
    if pr_s >= 1.8 and dom_cat == "CONTROLE_EXPORT" and n_shocks >= 4:
        raw_pr = max(raw_pr, 0.75 * pr_s * max(den_mod, 1.0))

    tot_raw = raw_en + raw_sat + raw_port + raw_pr + raw_corrob
    if tot_raw > 1e-6:
        c_en = round(100.0 * raw_en / tot_raw)
        c_sat = round(100.0 * raw_sat / tot_raw)
        c_port = round(100.0 * raw_port / tot_raw)
        c_pr = round(100.0 * raw_pr / tot_raw)
        c_cor = max(0, 100 - (c_en + c_sat + c_port + c_pr))
    else:
        c_en = c_sat = c_port = c_pr = c_cor = 0

    contributions = {"energy_pct": int(c_en), "sat_pct": int(c_sat), "port_pct": int(c_port), "press_pct": int(c_pr), "corrob_pct": int(c_cor)}
    top_provs = str(row.get("top_provinces") or "provinces productrices")
    ports_used = str(row.get("china_ports_used") or "+".join(MINERAL_EXPORT_PORTS.get(mineral, [])))
    why_bullets: list[dict] = []

    if en_s >= 1.8:
        z_tot = row.get("z_total_yoy")
        z_hyd = row.get("z_hydro_share_yoy")
        if pd.notna(z_hyd) and float(z_hyd) <= -1.6 and (pd.isna(z_tot) or float(z_tot) > -1.4):
            detail = f"Effondrement de la part hydroélectrique ({float(z_hyd):+.2f}σ) dans les provinces {top_provs} — rationnement industriel probable malgré une demande globale forte."
        else:
            detail = f"Tension électrique anormale (+{en_s:.2f}σ sur Ember) dans les provinces clés {top_provs} — signal historique de restrictions énergétiques ou d'arrêts de fours."
        why_bullets.append({"sensor": "Énergie (Ember)", "level": "high", "text": detail})
    elif en_s >= 1.0:
        why_bullets.append({"sensor": "Énergie (Ember)", "level": "medium", "text": f"Légère tension électrique (+{en_s:.2f}σ) relevée sur {top_provs}, sous le seuil critique (1.8σ)."})

    if sat_s >= 1.8 and sat_c > 0:
        obs_d = str(row.get("sat_obs_date") or "")[:10]
        sat_idx = row.get("sat_iami_index")
        idx_str = f" (activité au percentile {float(sat_idx):.0f}/100)" if pd.notna(sat_idx) else ""
        if mineral == "Magnesium":
            detail = f"Refroidissement thermique brutal détecté par Landsat-8/9 sur les fours de Fugu (-{sat_s:.2f}σ le {obs_d}){idx_str} — preuve physique directe d'arrêt ou de baisse de charge."
        else:
            detail = f"Baisse optique significative sur Sentinel-2 (-{sat_s:.2f}σ le {obs_d}, après masque neige/nuages NDSI){idx_str}."
        why_bullets.append({"sensor": "Satellite (IAMI)", "level": "high", "text": detail})
    elif sat_s >= 1.0 and sat_c > 0:
        why_bullets.append({"sensor": "Satellite (IAMI)", "level": "medium", "text": f"Activité satellitaire modérément en retrait (-{sat_s:.2f}σ), à surveiller au prochain passage."})

    if port_s >= 1.8:
        why_bullets.append({"sensor": "Ports (PortWatch)", "level": "high", "text": f"Chute anormale du tonnage maritime exporté (-{port_s:.2f}σ AIS) aux ports {ports_used}."})
    elif port_s >= 1.0:
        why_bullets.append({"sensor": "Ports (PortWatch)", "level": "medium", "text": f"Ralentissement modéré des départs maritimes (-{port_s:.2f}σ) observé sur {ports_used}."})

    if pr_s >= 1.8:
        hl = str(row.get("top_headline_summary") or "")
        cat_fr = {"CONTROLE_EXPORT": "Contrôle officiel / Licences d'exportation", "COUPURE_ENERGIE_USINE": "Coupures d'énergie / Fermetures", "PENURIE_MARCHE": "Pénurie / Tension aiguë sur les prix", "MINE_LOGISTIQUE": "Perturbation minière ou frontalière"}.get(dom_cat, "Tension supply chain")
        why_bullets.append({"sensor": "Presse (Google News NLP)", "level": "high", "text": f"Pic d'actualités critiques ({n_shocks} articles choc, Stress +{pr_s:.2f}σ) — {cat_fr}. Ex. : « {hl[:110]} »."})
    elif pr_s >= 0.9:
        why_bullets.append({"sensor": "Presse (Google News NLP)", "level": "medium", "text": f"Quelques signaux médiatiques de tension (+{pr_s:.2f}σ), sans consensus de crise généralisée."})

    if n_corrob >= 2:
        why_bullets.append({"sensor": "Corroboration Multi-Sources", "level": "high", "text": f"{n_corrob} capteurs indépendants convergent sur [t-1, t], portant la confiance globale à {float(row.get('global_confidence') or 0):.2f} (Noisy-OR)."})

    if not why_bullets:
        why_bullets.append({"sensor": "Surveillance Nominale", "level": "low", "text": f"Aucun capteur amont ne dépasse les seuils d'anomalie sur {top_provs} ni aux ports {ports_used}."})

    if pr_s >= 1.8 and dom_cat == "CONTROLE_EXPORT":
        dominant_cause = "Choc Réglementaire / Contrôle à l'Exportation"
        checklist = [
            f"Vérifier auprès de vos fournisseurs chinois ({mineral}) l'obtention effective de leurs licences MOFCOM et les délais douaniers.",
            "Auditer la couverture de vos stocks européens (semaines de sécurité) et identifier les grades soumis à restriction.",
            "Consulter l'onglet 'Sourcing Alternatif Mondial' pour solliciter des devis hors Chine (Europe, Vietnam, Australie, Amériques).",
            "Lire les dépêches Reuters/presse ci-dessous pour vérifier la date exacte d'application et les exemptions.",
        ]
    elif en_s >= 1.8 or sat_s >= 1.8:
        dominant_cause = "Choc Physique Amont (Énergie / Production Usines)"
        checklist = [
            f"Contacter directement les usines partenaires dans les provinces en rouge ({top_provs}) pour vérifier leur taux de marche.",
            "Contrôler les clauses de force majeure (rationnement électrique / inspections) et les volumes déjà en transit maritime.",
            f"Suivre les expéditions sur {ports_used} et évaluer les alternatives hors Chine dans l'onglet Sourcing Alternatif.",
            "Arbitrer en comité achats la pertinence d'une commande tampon avant la répercussion sur les prix spot (€/t).",
        ]
    elif port_s >= 1.8:
        dominant_cause = "Tension Logistique / Portuaire Export"
        checklist = [
            f"Interroger vos transitaires sur l'engorgement et les allocations conteneurs au départ de {ports_used}.",
            "Suivre les navires en route vers Rotterdam / Anvers / Hambourg (délai de mer 35–50 j).",
            "Croiser avec les fournisseurs pour savoir si le ralentissement est purement portuaire ou lié aux usines.",
        ]
    elif pr_s >= 1.8:
        dominant_cause = "Tension Marché / Pénurie Signalée dans la Presse"
        checklist = [
            "Parcourir les articles classés choc pour distinguer une rupture physique réelle d'un pic spéculatif ponctuel.",
            f"Croiser avec les cotations spot (€/t) et les retours fournisseurs dans les provinces {top_provs}.",
            "Surveiller le prochain passage satellite et les départs portuaires pour confirmer le signal.",
        ]
    else:
        dominant_cause = "Régime Nominal (Aucune alerte critique)"
        checklist = [
            "Poursuivre le suivi mensuel normal des livraisons, prix unitaires (€/t) et annonces réglementaires.",
            f"Garder un œil sur les provinces clés ({top_provs}) et actualiser le panel de fournisseurs alternatifs hors Chine.",
        ]

    return {"contributions": contributions, "dominant_cause": dominant_cause, "why_bullets": why_bullets, "checklist": checklist}


def _compute_provincial_grid_stress(root: Path, months: list[str]) -> dict[str, list[float]]:
    ember_csv = root / "data/raw/ember/china_monthly_electricity.csv"
    if not ember_csv.exists():
        return {}
    em = normalize_ember_csv(ember_csv).copy()
    em["date"] = pd.to_datetime(em["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    em["generation_twh"] = pd.to_numeric(em["generation_twh"], errors="coerce")
    em["fuel_norm"] = em["electricity_source"].astype(str).str.strip().str.lower()

    prov_stress: dict[str, list[float]] = {}
    month_idx = pd.to_datetime([f"{m}-01" for m in months])

    for prov, grp in em.groupby("province"):
        piv = grp[grp["fuel_norm"].isin(["total generation", "coal", "hydro"])].pivot_table(
            index="date", columns="fuel_norm", values="generation_twh", aggfunc="sum"
        ).sort_index()
        if "total generation" not in piv.columns or len(piv) < 30:
            continue
        det_tot = causal_yoy_mad_cusum(piv["total generation"], min_history_months=24, lunar_neutral=True)
        if "hydro" in piv.columns:
            hshare = pd.Series(np.where(piv["total generation"] > 0, 100.0 * piv["hydro"] / piv["total generation"], np.nan), index=piv.index)
            det_hs = causal_seasonal_level_mad(hshare, min_seasonal_obs=8)
            h_rel = min(1.0, float(hshare.median()) / 15.0) if pd.notna(hshare.median()) else 0.0
            stress_s = np.maximum(-det_tot["z_mad"].fillna(0.0), h_rel * (-det_hs["z_mad"].fillna(0.0)))
        else:
            stress_s = -det_tot["z_mad"].fillna(0.0)
        stress_s = stress_s.clip(lower=0.0, upper=4.5).reindex(month_idx).fillna(0.0)
        prov_stress[str(prov)] = [round(float(v), 2) for v in stress_s.values]
    return prov_stress


def _load_nuiphao_monthly_sat_stress(root: Path, months: list[str]) -> list[float | None]:
    """Récupère les anomalies réelles Sentinel-2 de Nui Phao (Vietnam, POC-CV-03) pour le site hors-Chine."""
    s2_path = root / "data/processed/poc_cv_sentinel2_optical_iami_REAL.csv"
    if not s2_path.exists():
        return [None] * len(months)
    df = pd.read_csv(s2_path)
    sub = df[df["site_id"] == "POC-CV-03"].copy()
    if sub.empty:
        return [None] * len(months)
    sub["ym"] = pd.to_datetime(sub["observation_date"], errors="coerce").dt.strftime("%Y-%m")
    by_m = {}
    for ym, grp in sub.groupby("ym"):
        v = grp["iami_anomaly_score"].dropna()
        if not v.empty:
            by_m[ym] = round(max(0.0, float(-v.min())), 2)
    return [by_m.get(m, None) for m in months]


def build_webapp_bundle(root: str | Path = ".") -> dict:
    """Génère le bundle JSON/JS complet v3 (`webapp/sc_sentinel_data.js`) :
    - 162 sites mondiaux (97 Chine + 65 Hors-Chine) notés de façon transparente,
    - Prix unitaires européens réels (€/t) + % de dépendance réelle UE à la Chine,
    - Arbre de décision interprétable CART (décomposition Volume vs Prix par feuille) + trace mensuelle.
    """
    root = Path(root)
    fusion_path = root / "reports/sc_sentinel_fusion_timeseries_REAL.csv"
    if not fusion_path.exists():
        raise FileNotFoundError(f"Exécuter `fuse` d'abord : {fusion_path} absent.")

    fused = pd.read_csv(fusion_path, parse_dates=["date"]).sort_values(["mineral", "date"])
    months = sorted(fused["date"].dt.strftime("%Y-%m").unique().tolist())

    price_df = load_eurostat_prices_and_china_share(root)
    if not price_df.empty:
        fused = fused.merge(
            price_df[["date", "mineral", "eu_unit_price_eur_t", "eu_china_share_pct", "eu_extra_tonnes"]],
            on=["date", "mineral"],
            how="left",
        )
    else:
        fused["eu_unit_price_eur_t"] = np.nan
        fused["eu_china_share_pct"] = np.nan
        fused["eu_extra_tonnes"] = np.nan

    cart_model = fit_and_validate_cart(fused, price_df, max_depth=3, min_samples_leaf=14)
    conditional_risk = compute_empirical_conditional_risk(fused)
    prov_stress_map = _compute_provincial_grid_stress(root, months)
    nuiphao_sat = _load_nuiphao_monthly_sat_stress(root, months)
    fac_df = load_global_facilities_162(root)

    mineral_series: dict[str, dict] = {}
    china_dependency_summary: dict[str, dict] = {}

    for mineral, grp in fused.groupby("mineral"):
        grp = grp.set_index(grp["date"].dt.strftime("%Y-%m")).reindex(months)
        headlines_by_m = {}
        dossiers: list[dict] = []
        cart_trace: list[dict] = []

        for m in months:
            row = grp.loc[m]
            raw_j = row.get("top_headlines_json", "[]")
            if pd.notna(raw_j) and str(raw_j).strip().startswith("["):
                try:
                    headlines_by_m[m] = json.loads(str(raw_j))
                except Exception:
                    headlines_by_m[m] = []
            else:
                headlines_by_m[m] = []
            dossiers.append(compute_sensor_contributions_and_dossier(row, str(mineral)))

            if cart_model.get("tree") is not None:
                feat_row = {
                    "global_risk_score_100": float(row.get("global_risk_score_100") or 0.0),
                    "energy_stress_score": float(row.get("energy_stress_score") or 0.0),
                    "sat_stress_score": float(row.get("sat_stress_score") or 0.0) if pd.notna(row.get("sat_stress_score")) else 0.0,
                    "port_stress_score": float(row.get("port_stress_score") or 0.0) if pd.notna(row.get("port_stress_score")) else 0.0,
                    "press_stress_score": float(row.get("press_stress_score") or 0.0) if pd.notna(row.get("press_stress_score")) else 0.0,
                    "corroborating_sources_2m": float(row.get("corroborating_sources_2m") or 0.0),
                }
                leaf, path = predict_cart_row(cart_model["tree"], feat_row)
                cart_trace.append({"leaf_id": int(leaf["id"]), "path": path})
            else:
                cart_trace.append({"leaf_id": 0, "path": [0]})

        def _clean_arr(col: str, digits: int = 2):
            if col not in grp.columns:
                return [None] * len(months)
            return [round(float(v), digits) if pd.notna(v) else None for v in grp[col].values]

        cn_shares = grp["eu_china_share_pct"].dropna()
        rec_shares = grp.loc["2025-01":, "eu_china_share_pct"].dropna() if "2025-01" in grp.index else cn_shares
        prices_v = grp["eu_unit_price_eur_t"].dropna()
        n_cn_s = int(((fac_df["mineral"] == mineral) & (fac_df["is_china"])).sum())
        n_nc_s = int(((fac_df["mineral"] == mineral) & (~fac_df["is_china"])).sum())
        med_all = round(float(cn_shares.median()), 1) if not cn_shares.empty else None
        med_rec = round(float(rec_shares.median()), 1) if not rec_shares.empty else None
        china_dependency_summary[str(mineral)] = {
            "median_2019_2026_pct": med_all,
            "median_2025_2026_pct": med_rec,
            "median_china_share_pct": med_all,
            "recent_2025_26_china_share_pct": med_rec,
            "peak_price_eur_t": round(float(prices_v.max()), 0) if not prices_v.empty else None,
            "latest_price_eur_t": round(float(prices_v.iloc[-1]), 0) if not prices_v.empty else None,
            "n_china_sites": n_cn_s,
            "n_non_china_sites": n_nc_s,
            "china_sites_count": n_cn_s,
            "non_china_sites_count": n_nc_s,
        }

        mineral_series[str(mineral)] = {
            "risk_score": _clean_arr("global_risk_score_100", 1),
            "confidence": _clean_arr("global_confidence", 2),
            "alert_level": [str(v) if pd.notna(v) else "CALME" for v in grp["alert_level"].values],
            "corroborating_sources": [int(v) if pd.notna(v) else 0 for v in grp["corroborating_sources_2m"].values],
            "energy_stress": _clean_arr("energy_stress_score", 2),
            "sat_stress": _clean_arr("sat_stress_score", 2),
            "port_stress": _clean_arr("port_stress_score", 2),
            "press_stress": _clean_arr("press_stress_score", 2),
            "eu_delivered_tonnes": _clean_arr("eu_delivered_tonnes", 1),
            "eu_expected_tonnes": _clean_arr("eu_seasonal_expected_tonnes", 1),
            "eu_delivered_z": _clean_arr("eu_delivered_z_mad", 2),
            "eu_unit_price_eur_t": _clean_arr("eu_unit_price_eur_t", 0),
            "eu_china_share_pct": _clean_arr("eu_china_share_pct", 1),
            "eu_delivered_label": str(grp["eu_delivered_label"].dropna().iloc[0]) if "eu_delivered_label" in grp.columns and not grp["eu_delivered_label"].dropna().empty else "",
            "china_port_export_mt": _clean_arr("china_port_export_mt", 0),
            "linked_ports": MINERAL_EXPORT_PORTS.get(str(mineral), []),
            "evidence_trail": [str(v) if pd.notna(v) else "" for v in grp["evidence_trail"].values],
            "headlines": headlines_by_m,
            "dossiers": dossiers,
            "cart_trace": cart_trace,
            "cart_leaf_ids": [c["leaf_id"] for c in cart_trace],
            "cart_paths": [c["path"] for c in cart_trace],
        }

    # Calcul des notes mensuelles pour l'ensemble des 162 sites mondiaux (97 Chine + 65 Hors-Chine)
    coord_seen: dict[tuple[float, float], int] = {}
    facilities_payload: list[dict] = []

    for r in fac_df.itertuples(index=False):
        lat = float(r.latitude)
        lon = float(r.longitude)
        key = (round(lat, 3), round(lon, 3))
        occ = coord_seen.get(key, 0)
        coord_seen[key] = occ + 1
        if occ > 0:
            angle = occ * 2.39996
            rad = 0.024 * math.sqrt(occ)
            disp_lat = round(lat + rad * math.sin(angle), 5)
            disp_lon = round(lon + rad * math.cos(angle), 5)
        else:
            disp_lat, disp_lon = round(lat, 5), round(lon, 5)

        mineral = str(r.mineral)
        country = str(r.country)
        is_china = bool(r.is_china)
        prov = str(r.province)
        stage = str(getattr(r, "facility_stage", "") or "Processing")
        role_cat = str(getattr(r, "site_role", "") or "processing_or_downstream")
        product = str(getattr(r, "product", "") or mineral)
        status_txt = str(getattr(r, "status", "") or "")
        low_st = status_txt.lower()
        low_stage = (stage + " " + product).lower()

        m_data = mineral_series.get(mineral, {})
        sat_vec = m_data.get("sat_stress", [None] * len(months))
        port_vec = m_data.get("port_stress", [None] * len(months))
        press_vec = m_data.get("press_stress", [None] * len(months))
        m_risk_vec = m_data.get("risk_score", [0.0] * len(months))

        is_nuiphao = (str(r.facility_id) == "FAC-0053") or ("nui phao" in str(r.facility_name).lower())
        site_scores: list[int] = []
        p_vec = prov_stress_map.get(prov, [0.0] * len(months)) if is_china else [0.0] * len(months)

        if is_china:
            is_export_stage = any(k in low_stage for k in ("apt", "refin", "smelt", "separat", "downstream", "powder", "ferrotungsten"))
            has_local_sat = (
                (mineral == "Magnesium" and "fugu" in (str(r.facility_name) + " " + str(getattr(r, "location_text", ""))).lower())
                or (mineral == "Tungsten" and prov == "Henan")
                or (mineral == "Dysprosium" and prov == "Inner Mongolia")
            )
            scoring_mode = "Chine — 4 capteurs amont (Ember + Sat + Ports + Presse)"
            for idx_m in range(len(months)):
                s_prov = float(p_vec[idx_m]) if idx_m < len(p_vec) else 0.0
                s_sat = float(sat_vec[idx_m]) if (has_local_sat and sat_vec[idx_m] is not None) else 0.0
                s_port = float(port_vec[idx_m]) if port_vec[idx_m] is not None else 0.0
                s_press = float(press_vec[idx_m]) if press_vec[idx_m] is not None else 0.0
                export_w = 0.55 if is_export_stage else 0.30
                local_z = 0.50 * s_prov + (0.45 * s_sat if has_local_sat else 0.0) + export_w * max(s_port * 0.7, s_press * 0.85)
                local_score = 100.0 * (1.0 - math.exp(-0.62 * max(0.0, local_z)))
                glob_s = float(m_risk_vec[idx_m] or 0.0)
                site_scores.append(int(round(min(99.0, max(4.0, 0.70 * local_score + 0.30 * glob_s)))))
        else:
            # Sites Hors-Chine : notation transparente basée sur le statut opérationnel réel,
            # la géopolitique (sanctions Russie >= 2022-03, conflit Myanmar), le satellite local (Nui Phao),
            # et l'exposition indirecte au feedstock chinois (usines aval vs mines intégrées indépendantes).
            has_local_sat = is_nuiphao
            is_suspended = any(k in low_st for k in ("suspend", "care", "maintenance", "bankrupt", "closed", "idle", "halt"))
            is_planned = any(k in low_st for k in ("planned", "project", "trial", "construction", "commissioning", "develop"))
            is_integrated_mine = ("mine" in low_stage) or ("primary" in low_stage) or ("brine" in low_stage) or ("electrolyt" in low_stage)
            is_russia = country.lower() == "russia"
            is_myanmar = country.lower() == "myanmar"

            if is_nuiphao:
                scoring_mode = "Hors-Chine — Satellite Sentinel-2 local (POC-CV-03) + Marché"
            elif is_russia:
                scoring_mode = "Hors-Chine — Risque géopolitique / Sanctions UE (depuis mars 2022)"
            elif is_myanmar:
                scoring_mode = "Hors-Chine — Zone frontalière Kachin (exposition conflit / export Chine)"
            elif is_suspended or is_planned:
                scoring_mode = "Hors-Chine — Disponibilité structurelle (suspendu ou en développement)"
            elif is_integrated_mine:
                scoring_mode = "Hors-Chine — Alternative intégrée indépendante (faible dépendance Chine)"
            else:
                scoring_mode = "Hors-Chine — Raffinerie/Aval (exposition résiduelle au feedstock chinois)"

            base_s = 68.0 if is_suspended else (48.0 if is_planned else (14.0 if is_integrated_mine else 22.0))
            spill_w = 0.14 if is_integrated_mine else 0.38

            for idx_m, ym in enumerate(months):
                s_press = float(press_vec[idx_m]) if press_vec[idx_m] is not None else 0.0
                s_loc = float(nuiphao_sat[idx_m]) if (is_nuiphao and nuiphao_sat[idx_m] is not None) else 0.0
                val = base_s + spill_w * (100.0 * (1.0 - math.exp(-0.45 * s_press))) + (12.0 * min(3.0, s_loc) if is_nuiphao else 0.0)
                if is_russia and ym >= "2022-03":
                    val = max(val, 76.0)
                if is_myanmar and ym >= "2021-02":
                    val = max(val, 58.0 + (18.0 if ym >= "2024-05" else 0.0))
                site_scores.append(int(round(min(96.0, max(8.0, val)))))

        if is_china:
            div_tier = "Production Chine (4 capteurs amont)"
        elif is_russia or is_myanmar:
            div_tier = "Hors-Chine — Risque géopolitique / sanctions"
        elif is_suspended:
            div_tier = "Hors-Chine — Suspendu / Indisponible"
        elif is_planned:
            div_tier = "Hors-Chine — Projet / Montée en charge"
        elif is_integrated_mine:
            div_tier = "Alternative Intégrée Hors-Chine"
        else:
            div_tier = "Raffinerie Aval Hors-Chine (sensible feedstock)"

        facilities_payload.append({
            "id": str(r.facility_id),
            "name": str(r.facility_name),
            "mineral": mineral,
            "country": country,
            "is_china": is_china,
            "province": prov,
            "grid": str(getattr(r, "grid_operator", "") or "SGCC"),
            "lat": disp_lat,
            "lon": disp_lon,
            "true_lat": round(lat, 4),
            "true_lon": round(lon, 4),
            "stage": stage,
            "role_cat": role_cat,
            "product": product,
            "precision": str(getattr(r, "coordinate_quality", "") or "approximate"),
            "shared_centroid": int(getattr(r, "shared_centroid_count", 1) or 1),
            "status_note": status_txt,
            "source_url": str(getattr(r, "source_url", "") or ""),
            "sat_monitored": bool(has_local_sat),
            "scoring_mode": scoring_mode,
            "scoring_basis": scoring_mode,
            "diversification_tier": div_tier,
            "linked_ports": MINERAL_EXPORT_PORTS.get(mineral, []) if is_china else [],
            "scores": site_scores,
            "prov_stress": [round(float(x), 2) for x in p_vec],
        })

    geojson_path = root / "data/processed/poc_cv_footprints_verified.geojson"
    verified_geojson = json.loads(geojson_path.read_text(encoding="utf-8")) if geojson_path.exists() else {"type": "FeatureCollection", "features": []}

    ports_payload = [{"name": name, "lat": lat, "lon": lon, "role": desc} for name, (lat, lon, desc) in PORT_COORDS.items()]
    crisis_eval = _evaluate_ground_truth_crises(fused)

    bundle = {
        "version": "3.0",
        "generated_at": "2026-12-01",
        "months": months,
        "minerals": ["Tungsten", "Magnesium", "Dysprosium"],
        "shortcuts": CRISIS_SHORTCUTS,
        "china_dependency": china_dependency_summary,
        "conditional_risk": conditional_risk,
        "cart_model": cart_model,
        "crisis_validation": crisis_eval,
        "series": mineral_series,
        "facilities": facilities_payload,
        "ports": ports_payload,
        "verified_footprints": verified_geojson,
    }

    webapp_dir = root / "webapp"
    webapp_dir.mkdir(parents=True, exist_ok=True)
    js_path = webapp_dir / "sc_sentinel_data.js"
    js_content = "window.SC_SENTINEL_DATA = " + json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + ";\n"
    js_path.write_text(js_content, encoding="utf-8")

    return {
        "webapp_data_js": str(js_path),
        "months_count": len(months),
        "facilities_total": len(facilities_payload),
        "facilities_china": sum(1 for f in facilities_payload if f["is_china"]),
        "facilities_non_china": sum(1 for f in facilities_payload if not f["is_china"]),
        "china_dependency": china_dependency_summary,
        "cart_summary": {
            "max_leaf_prob_pct": cart_model.get("max_leaf_prob_pct"),
            "top_leaf_lift": cart_model.get("top_leaf_lift"),
            "walkforward": cart_model.get("walkforward"),
        },
        "size_kb": round(js_path.stat().st_size / 1024.0, 1),
    }
