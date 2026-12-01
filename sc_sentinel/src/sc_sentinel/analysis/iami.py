from __future__ import annotations

import math
import numpy as np
import pandas as pd


def compute_iami_series(
    df: pd.DataFrame,
    signal_col: str,
    higher_is_more_active: bool = True,
    min_history: int = 8,
    multi_sensor_corroborated: bool = False,
) -> pd.DataFrame:
    """Calcule les 3 sorties explicables de l'Industrial Activity Monitoring Index (IAMI) sans fuite temporelle.

    Sorties produites pour chaque observation t (utilisant uniquement l'historique strict tau < t) :
    1. `iami_activity_index` in [0, 100] : percentile empirique causal de l'activité physique du site.
    2. `iami_anomaly_score` in R : Z-score robuste (médiane / MAD saisonnier) sur le signal physique.
    3. `iami_data_confidence` in [0, 1] : score multiplicatif auditant polygone vérifié, nuages et fraîcheur.
    """
    if df.empty or signal_col not in df.columns:
        return df.copy()

    out = df.sort_values("observation_date").reset_index(drop=True).copy()
    dates = pd.to_datetime(out["observation_date"])
    vals = pd.to_numeric(out[signal_col], errors="coerce").astype(float)
    if not higher_is_more_active:
        vals = -vals

    activity_idx = []
    anomaly_scores = []
    confidences = []
    snow_cloud_flags = []

    has_ndsi_proxy = (signal_col == "bsi_bare_mineral") and ("mndwi_water_slurry" in out.columns)
    ndsi_vals = pd.to_numeric(out["mndwi_water_slurry"], errors="coerce") if has_ndsi_proxy else None

    for i in range(len(out)):
        t = dates.iloc[i]
        v = vals.iloc[i]
        is_verified = str(out.get("coordinate_quality", pd.Series(["approximate"] * len(out))).iloc[i]) == "verified_polygon"
        cloud_frac = min(1.0, max(0.0, float(out.get("scene_cloud_pct", pd.Series([0.0] * len(out))).iloc[i]) / 100.0))
        valid_frac = min(1.0, max(0.0, float(out.get("valid_pixel_pct", pd.Series([100.0] * len(out))).iloc[i]) / 100.0))
        dt_gap_days = float((t - dates.iloc[i - 1]).days) if i > 0 else 15.0
        sensor_factor = 1.0 if multi_sensor_corroborated else 0.75

        # Garde-fou physique optique (NDSI = (B03 - B11)/(B03 + B11) == mndwi_water_slurry) :
        # Sur une fosse minière terrestre, la neige hivernale ou un nuage fin localisé juste au-dessus
        # du polygone fait bondir NDSI (> -0.05 ou > médiane passée + 0.12) et inverse artificiellement le BSI.
        is_snow_or_local_cloud = False
        if has_ndsi_proxy and ndsi_vals is not None and pd.notna(ndsi_vals.iloc[i]):
            cur_ndsi = float(ndsi_vals.iloc[i])
            past_ndsi = ndsi_vals.iloc[:i].dropna()
            clear_past_ndsi = past_ndsi[past_ndsi < -0.05]
            ndsi_med = float(clear_past_ndsi.median()) if len(clear_past_ndsi) >= 4 else -0.22
            if cur_ndsi > -0.05 or (cur_ndsi - ndsi_med) > 0.12:
                is_snow_or_local_cloud = True
        snow_cloud_flags.append(is_snow_or_local_cloud)

        # Garde-fou strict : Data Confidence = 0 si polygone non vérifié OU scène contaminée neige/nuage local !
        conf = (
            (0.0 if (not is_verified or is_snow_or_local_cloud) else 1.0)
            * ((1.0 - cloud_frac) ** 1.2)
            * valid_frac
            * math.exp(-max(0.0, dt_gap_days - 35.0) / 60.0)
            * sensor_factor
        )
        confidences.append(round(min(1.0, max(0.0, conf)), 3))

        valid_past_mask = pd.Series([not f for f in snow_cloud_flags[:i]], index=vals.iloc[:i].index)
        past = vals.iloc[:i][valid_past_mask].dropna() if i > 0 else pd.Series(dtype=float)
        if is_snow_or_local_cloud or pd.isna(v) or len(past) < min_history:
            activity_idx.append(np.nan)
            anomaly_scores.append(np.nan)
            continue

        # 1. Activity Index [0, 100] = fonction de répartition empirique causale sur l'historique passé
        pct_rank = float((past <= v).mean()) * 100.0
        activity_idx.append(round(pct_rank, 1))

        # 2. Activity Anomaly Score = Z-score robuste (MAD) sur fenêtre saisonnière (m +/- 2 mois) si assez d'obs
        past_dates = dates.iloc[:i].loc[past.index]
        m_diff = (past_dates.dt.month - t.month) % 12
        seasonal_past = past[(m_diff <= 2) | (m_diff >= 10)]
        ref = seasonal_past if len(seasonal_past) >= 6 else past
        med = float(ref.median())
        mad = float((ref - med).abs().median())
        scale = max(1.4826 * mad, abs(med) * 0.05, 0.25 if "lst" in signal_col else 0.015)
        anomaly_scores.append(round(float((v - med) / scale), 2))

    out["snow_or_cloud_masked"] = snow_cloud_flags
    out["iami_activity_index"] = activity_idx
    out["iami_anomaly_score"] = anomaly_scores
    out["iami_data_confidence"] = confidences
    return out
