from __future__ import annotations

import math
import numpy as np
import pandas as pd

try:
    from scipy.stats import pearsonr as _scipy_pearsonr, spearmanr as _scipy_spearmanr
except ImportError:  # Fallback pur NumPy/math si scipy n'est pas installé dans l'environnement courant
    _scipy_pearsonr = None
    _scipy_spearmanr = None


def _approx_two_sided_t_pvalue(r: float, n: int) -> float:
    """Approximation précise (Wallace / Cornfield-Tukey) de la p-value bilatérale Student-t sous H0: r=0."""
    if np.isnan(r) or n <= 2:
        return float("nan")
    if abs(r) >= 1.0:
        return 0.0
    df = n - 2
    t2 = (r * r * df) / max(1e-15, 1.0 - r * r)
    # Transformation normale précise de Wallace (erreur < 1e-4 dès df >= 3)
    z = math.sqrt(max(0.0, df * math.log1p(t2 / df) * (1.0 - 1.0 / (2.0 * df))))
    return float(math.erfc(z / math.sqrt(2.0)))


def benjamini_hochberg_fdr(pvalues: pd.Series) -> pd.Series:
    """Correction des tests multiples par contrôle du False Discovery Rate (Benjamini-Hochberg)."""
    out = pd.Series(np.nan, index=pvalues.index, dtype=float)
    valid_mask = pvalues.notna() & np.isfinite(pvalues.astype(float))
    m = int(valid_mask.sum())
    if m == 0:
        return out
    vals = pvalues.loc[valid_mask].astype(float).to_numpy()
    order = np.argsort(vals)
    ranked_p = vals[order]
    ranks = np.arange(1, m + 1, dtype=float)
    q = ranked_p * (m / ranks)
    q = np.minimum.accumulate(q[::-1])[::-1]
    q = np.clip(q, 0.0, 1.0)
    restored = np.empty_like(q)
    restored[order] = q
    out.loc[valid_mask] = restored
    return out


def monthly_nearby_power_proxy(
    monthly_assets: pd.DataFrame,
    nearby_map: pd.DataFrame,
    balanced_panel_only: bool = True,
) -> pd.DataFrame:
    """Agrège les émissions mensuelles Climate TRACE des centrales proches d'un site.

    Par défaut (`balanced_panel_only=True`), restreint la somme aux actifs observés sur
    l'ensemble de la fenêtre temporelle du site afin d'éviter des ruptures artificielles
    dues à l'entrée/sortie d'un actif dans l'inventaire.
    La sortie est un proxy d'activité thermique locale et NON une mesure d'électricité
    produite (MWh), encore moins de l'électricité livrée au site industriel.
    """
    columns = [
        "region", "province", "date", "energy_value", "energy_metric", "energy_units",
        "nearby_asset_count", "panel_balanced", "mean_distance_km", "energy_source", "interpretation",
    ]
    if monthly_assets.empty or nearby_map.empty:
        return pd.DataFrame(columns=columns)
    required_m = {"ct_source_id", "date", "emissions_quantity", "gas"}
    required_n = {"facility_id", "province", "ct_source_id", "distance_km"}
    if not required_m.issubset(monthly_assets.columns):
        raise ValueError(f"monthly_assets : colonnes manquantes {required_m - set(monthly_assets.columns)}")
    if not required_n.issubset(nearby_map.columns):
        raise ValueError(f"nearby_map : colonnes manquantes {required_n - set(nearby_map.columns)}")

    m = monthly_assets.copy()
    m["ct_source_id"] = m.ct_source_id.astype(str)
    m["date"] = pd.to_datetime(m.date).dt.to_period("M").dt.to_timestamp()
    m["emissions_quantity"] = pd.to_numeric(m.emissions_quantity, errors="coerce")
    m = m.dropna(subset=["date", "emissions_quantity"])
    n = nearby_map.copy()
    n["ct_source_id"] = n.ct_source_id.astype(str)
    joined = n.merge(m, on="ct_source_id", how="inner", suffixes=("_asset", "_series"))
    if joined.empty:
        return pd.DataFrame(columns=columns)

    rows = []
    for (facility_id, gas), fac_df in joined.groupby(["facility_id", "gas"], dropna=False):
        n_dates = fac_df["date"].nunique()
        is_balanced = False
        working = fac_df
        if balanced_panel_only and n_dates > 1:
            asset_date_counts = fac_df.groupby("ct_source_id")["date"].nunique()
            complete_assets = asset_date_counts[asset_date_counts == n_dates].index
            if len(complete_assets) > 0:
                working = fac_df[fac_df["ct_source_id"].isin(complete_assets)]
                is_balanced = True
        elif n_dates <= 1:
            is_balanced = True

        for date, group in working.groupby("date"):
            emissions = group.groupby("ct_source_id").emissions_quantity.sum(min_count=1)
            rows.append({
                "region": str(facility_id),
                "province": str(group.province.iloc[0]),
                "date": pd.Timestamp(date),
                "energy_value": emissions.sum(min_count=1),
                "energy_metric": "nearby_power_asset_monthly_emissions_proxy",
                "energy_units": next((u for u in group.get("emissions_unit", pd.Series(dtype=object)).dropna().astype(str) if u), "API units"),
                "nearby_asset_count": int(group.ct_source_id.nunique()),
                "panel_balanced": is_balanced,
                "mean_distance_km": float(group.groupby("ct_source_id").distance_km.first().mean()),
                "energy_source": "Climate TRACE API v7",
                "gas": gas,
                "interpretation": "Somme des émissions mensuelles estimées d'actifs power proches (panel cylindré si disponible); ne représente ni MWh générés ni consommation livrée au site.",
            })
    return pd.DataFrame(rows).sort_values(["region", "date"]).reset_index(drop=True)


def province_energy_for_join(ember_totals: pd.DataFrame, value_col: str = "generation_twh") -> pd.DataFrame:
    if ember_totals.empty:
        return pd.DataFrame(columns=["region", "date", "energy_value", "energy_metric", "energy_units", "energy_source"])
    d = ember_totals.copy()
    return pd.DataFrame({
        "region": d.province.astype(str).str.strip(),
        "date": pd.to_datetime(d.date).dt.to_period("M").dt.to_timestamp(),
        "energy_value": pd.to_numeric(d[value_col], errors="coerce"),
        "energy_metric": "province_total_electricity_generation",
        "energy_units": "TWh/month",
        "energy_source": "Ember China Electricity Data",
    }).dropna(subset=["date", "energy_value"])


def national_energy_for_join(ember_totals: pd.DataFrame, require_complete_panel: bool = True) -> pd.DataFrame:
    """Construit un proxy national en sommant les totaux provinciaux Ember par mois.

    Écarte par défaut les mois incomplets où certaines provinces du panel n'ont pas encore
    publié leurs données, afin d'éviter de fausses chutes nationales en fin de série.
    """
    cols = ["region", "date", "energy_value", "energy_metric", "energy_units", "energy_source"]
    if ember_totals.empty:
        return pd.DataFrame(columns=cols)
    data = ember_totals.copy()
    data["date"] = pd.to_datetime(data["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    data["generation_twh"] = pd.to_numeric(data["generation_twh"], errors="coerce")
    data = data.dropna(subset=["date", "province", "generation_twh"])
    if data.empty:
        return pd.DataFrame(columns=cols)

    grouped = data.groupby("date", as_index=False).agg(
        generation_twh=("generation_twh", lambda s: s.sum(min_count=1)),
        n_provinces=("province", "nunique"),
    )
    if require_complete_panel and not grouped.empty:
        expected_provinces = int(grouped["n_provinces"].max())
        grouped = grouped[grouped["n_provinces"] == expected_provinces].copy()

    if grouped.empty:
        return pd.DataFrame(columns=cols)
    grouped["region"] = "China"
    grouped["energy_value"] = grouped.pop("generation_twh")
    grouped["energy_metric"] = "china_total_generation_sum_of_provinces"
    grouped["energy_units"] = "TWh/month"
    grouped["energy_source"] = "Ember China Electricity Data (balanced sum of provincial totals)"
    return grouped[cols].reset_index(drop=True)


def _safe_corr(x: pd.Series, y: pd.Series):
    if len(x) < 3 or x.nunique() < 2 or y.nunique() < 2:
        return np.nan, np.nan, np.nan, np.nan
    if _scipy_pearsonr is not None and _scipy_spearmanr is not None:
        p = _scipy_pearsonr(x, y)
        s = _scipy_spearmanr(x, y)
        return float(p.statistic), float(p.pvalue), float(s.statistic), float(s.pvalue)
    xv = x.to_numpy(dtype=float)
    yv = y.to_numpy(dtype=float)
    pr = float(np.corrcoef(xv, yv)[0, 1])
    rx = x.rank(method="average").to_numpy(dtype=float)
    ry = y.rank(method="average").to_numpy(dtype=float)
    sr = float(np.corrcoef(rx, ry)[0, 1])
    n = len(xv)
    return pr, _approx_two_sided_t_pvalue(pr, n), sr, _approx_two_sided_t_pvalue(sr, n)


def lagged_correlations(
    energy: pd.DataFrame,
    tungsten: pd.DataFrame,
    energy_value_col: str = "energy_value",
    tungsten_value_col: str = "value",
    region_col: str = "region",
    date_col: str = "date",
    min_observations: int = 18,
    lags: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6),
    as_of_date: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Corrélations exploratoires. lag=+k : énergie(t) comparée à la matière(t+k).

    Garanties méthodologiques :
    - Séparation stricte de chaque `energy_metric` (jamais de moyenne implicite entre Coal/Hydro/Total).
    - Filtrage des valeurs infinies (`pct_change` après un mois à 0).
    - Protection bitemporelle (`as_of_date` filtre `available_at <= as_of_date` contre le look-ahead bias).
    - Correction des tests multiples par Benjamini-Hochberg (`spearman_q_fdr_bh`, `pearson_q_fdr_bh`).
    """
    if energy.empty or tungsten.empty:
        return pd.DataFrame()
    en = energy.copy()
    tw = tungsten.copy()

    if as_of_date is not None:
        cutoff = pd.Timestamp(as_of_date)
        if "available_at" in en.columns:
            en_avail = pd.to_datetime(en["available_at"], errors="coerce")
            en = en[en_avail.isna() | (en_avail <= cutoff)]
        if "available_at" in tw.columns:
            tw_avail = pd.to_datetime(tw["available_at"], errors="coerce")
            tw = tw[tw_avail.isna() | (tw_avail <= cutoff)]

    en[date_col] = pd.to_datetime(en[date_col], errors="coerce").dt.to_period("M").dt.to_timestamp()
    tw[date_col] = pd.to_datetime(tw[date_col], errors="coerce").dt.to_period("M").dt.to_timestamp()
    en[energy_value_col] = pd.to_numeric(en[energy_value_col], errors="coerce")
    tw[tungsten_value_col] = pd.to_numeric(tw[tungsten_value_col], errors="coerce")
    en = en.replace([np.inf, -np.inf], np.nan).dropna(subset=[region_col, date_col, energy_value_col])
    tw = tw.replace([np.inf, -np.inf], np.nan).dropna(subset=[region_col, date_col, tungsten_value_col])
    if en.empty or tw.empty:
        return pd.DataFrame()

    if "energy_metric" not in en.columns:
        en["energy_metric"] = "unknown"
    if "energy_source" not in en.columns:
        en["energy_source"] = "unknown"

    rows = []
    tw_metric_cols = [c for c in ("metric", "source", "data_level", "unit") if c in tw.columns]
    en_metric_cols = ["energy_metric", "energy_source"]

    for region, tw_region in tw.groupby(region_col):
        en_region = en[en[region_col].astype(str) == str(region)]
        if en_region.empty:
            continue
        tw_groups = tw_region.groupby(tw_metric_cols, dropna=False) if tw_metric_cols else [((), tw_region)]
        en_groups = en_region.groupby(en_metric_cols, dropna=False)
        for (en_metric_name, en_source_name), en_group in en_groups:
            en_series = en_group.groupby(date_col)[energy_value_col].mean().sort_index()
            for _, tw_group in tw_groups:
                tw_series = tw_group.groupby(date_col)[tungsten_value_col].mean().sort_index()
                start = min(en_series.index.min(), tw_series.index.min())
                end = max(en_series.index.max(), tw_series.index.max())
                calendar = pd.date_range(start, end, freq="MS")
                base = pd.DataFrame({
                    "energy": en_series.reindex(calendar),
                    "tungsten": tw_series.reindex(calendar),
                }, index=calendar)
                metric = tw_group.metric.iloc[0] if "metric" in tw_group else "unknown"
                source = tw_group.source.iloc[0] if "source" in tw_group else "unknown"
                data_level = str(tw_group.data_level.iloc[0]) if "data_level" in tw_group else "unknown"
                unit = tw_group.unit.iloc[0] if "unit" in tw_group else "unknown"
                is_trade_proxy = data_level.strip().lower() == "trade_proxy"
                caveat = (
                    "Association exploratoire sur PROXY COMMERCIAL (exportations/importations ≠ production physique); "
                    "influencé par les stocks, licences douanières et délais maritimes."
                    if is_trade_proxy
                    else "Association temporelle exploratoire; ne démontre ni alimentation électrique directe ni causalité."
                )
                for transform in ("levels", "monthly_pct_change", "yoy_pct_change"):
                    if transform == "levels":
                        transformed = base.copy()
                    elif transform == "monthly_pct_change":
                        transformed = base.pct_change(fill_method=None)
                    else:
                        transformed = base.pct_change(12, fill_method=None)
                    transformed = transformed.replace([np.inf, -np.inf], np.nan)
                    for lag in lags:
                        paired = pd.DataFrame({
                            "energy_t": transformed.energy,
                            "tungsten_t_plus_k": transformed.tungsten.shift(-int(lag)),
                        }).replace([np.inf, -np.inf], np.nan).dropna()
                        n = len(paired)
                        pearson_r, pearson_p, spearman_r, spearman_p = _safe_corr(
                            paired.energy_t, paired.tungsten_t_plus_k
                        )
                        if n < min_observations:
                            status = "insufficient_observations"
                            pearson_r = pearson_p = spearman_r = spearman_p = np.nan
                        elif pd.isna(pearson_r):
                            status = "constant_series"
                        else:
                            status = "exploratory_association_not_causality"
                        rows.append({
                            "region": str(region),
                            "energy_metric": str(en_metric_name),
                            "energy_source": str(en_source_name),
                            "tungsten_metric": metric,
                            "tungsten_unit": unit,
                            "tungsten_source": source,
                            "data_level": data_level,
                            "is_trade_proxy": is_trade_proxy,
                            "transform": transform,
                            "energy_lead_months": int(lag),
                            "n": n,
                            "pearson_r": pearson_r,
                            "pearson_p": pearson_p,
                            "spearman_r": spearman_r,
                            "spearman_p": spearman_p,
                            "status": status,
                            "interpretation": caveat,
                        })
    result_df = pd.DataFrame(rows)
    if not result_df.empty:
        result_df["pearson_q_fdr_bh"] = benjamini_hochberg_fdr(result_df["pearson_p"])
        result_df["spearman_q_fdr_bh"] = benjamini_hochberg_fdr(result_df["spearman_p"])
    return result_df

