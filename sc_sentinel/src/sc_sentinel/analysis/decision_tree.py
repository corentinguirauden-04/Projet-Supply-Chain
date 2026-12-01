from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pandas as pd


EUROSTAT_PRICE_GROUPS: dict[str, list[str]] = {
    "Magnesium": ["81041100", "81041900"],
    "Tungsten": ["28418000", "81011000"],
    "Dysprosium": ["280530"],
}

FEATURE_SPECS: list[tuple[str, str, str]] = [
    ("global_risk_score_100", "Note Risque SC Sentinel", "/100"),
    ("energy_stress_score", "Tension Énergie (Ember)", "σ"),
    ("sat_stress_score", "Anomalie Satellite (IAMI)", "σ"),
    ("port_stress_score", "Stress Ports Chine (PortWatch)", "σ"),
    ("press_stress_score", "Alerte Presse (Google News NLP)", "σ"),
    ("corroborating_sources_2m", "Capteurs corroborés (2m)", " sources"),
]


def load_eurostat_prices_and_china_share(root: str | Path) -> pd.DataFrame:
    """Calcule les prix unitaires réels (€/tonne) et le % de dépendance UE à la Chine depuis Comext."""
    root = Path(root)
    cn_path = root / "data/raw/eurostat/comext_EU27_CN_qty_val_2019.csv"
    ex_path = root / "data/raw/eurostat/comext_EU27_EXTRA_qty_val_2019.csv"
    if not cn_path.exists():
        return pd.DataFrame()

    def _piv(path: Path) -> pd.DataFrame:
        raw = pd.read_csv(path)
        p = raw.pivot_table(
            index=["TIME_PERIOD", "product"],
            columns="indicators",
            values="OBS_VALUE",
            aggfunc="sum",
        ).reset_index()
        p["tonnes"] = pd.to_numeric(p.get("QUANTITY_IN_100KG", 0.0), errors="coerce").fillna(0.0) / 10.0
        p["eur"] = pd.to_numeric(p.get("VALUE_IN_EUROS", 0.0), errors="coerce").fillna(0.0)
        return p

    pcn = _piv(cn_path)
    pex = _piv(ex_path) if ex_path.exists() else pd.DataFrame()

    rows = []
    for mineral, codes in EUROSTAT_PRICE_GROUPS.items():
        gcn = pcn[pcn["product"].astype(str).isin(codes)].groupby("TIME_PERIOD")[["tonnes", "eur"]].sum()
        if not pex.empty:
            gex = pex[pex["product"].astype(str).isin(codes)].groupby("TIME_PERIOD")[["tonnes", "eur"]].sum()
            j = gcn.join(gex, lsuffix="_cn", rsuffix="_ext", how="outer").fillna(0.0)
        else:
            j = gcn.rename(columns={"tonnes": "tonnes_cn", "eur": "eur_cn"}).copy()
            j["tonnes_ext"] = j["tonnes_cn"]
            j["eur_ext"] = j["eur_cn"]

        j.index = pd.to_datetime(j.index.astype(str).str.replace("M", "-"), errors="coerce").to_period("M").to_timestamp()
        j = j[j.index.notna()].sort_index()
        full_idx = pd.date_range(j.index.min(), j.index.max(), freq="MS")
        j = j.reindex(full_idx, fill_value=0.0)

        # Exiger >= 2.0 tonnes (1.0 t pour Dysprosium) pour éviter qu'un échantillon de 100 kg crée un prix unitaire aberrant
        min_t = 1.0 if mineral == "Dysprosium" else 2.0
        price_cn = np.where(j["tonnes_cn"] >= min_t, j["eur_cn"] / j["tonnes_cn"], np.nan)
        price_ext = np.where(j["tonnes_ext"] >= min_t, j["eur_ext"] / j["tonnes_ext"], np.nan)
        # Prix unitaire principal : Chine si disponible, sinon Extra-UE (ex. mois à 0 t Chine en fév. 2026)
        unit_price = np.where(np.isfinite(price_cn), price_cn, price_ext)
        cn_share = np.where(j["tonnes_ext"] > 0, np.clip(100.0 * j["tonnes_cn"] / j["tonnes_ext"], 0.0, 100.0), np.nan)

        for dt, t_cn, t_ext, eur_cn, pr, sh in zip(j.index, j["tonnes_cn"], j["tonnes_ext"], j["eur_cn"], unit_price, cn_share):
            rows.append({
                "date": dt,
                "mineral": mineral,
                "eu_cn_tonnes": round(float(t_cn), 2),
                "eu_extra_tonnes": round(float(t_ext), 2),
                "eu_cn_value_eur": round(float(eur_cn), 0),
                "eu_unit_price_eur_t": round(float(pr), 1) if np.isfinite(pr) else np.nan,
                "eu_china_share_pct": round(float(sh), 1) if np.isfinite(sh) else np.nan,
            })
    return pd.DataFrame(rows).sort_values(["mineral", "date"]).reset_index(drop=True)


def build_supervised_shock_dataset(fused: pd.DataFrame, price_df: pd.DataFrame) -> pd.DataFrame:
    """Construit la table supervisée causale (features à t -> cibles aval Volume & Prix sur [t+1..t+4])."""
    df = fused.copy()
    df["date"] = pd.to_datetime(df["date"])
    if not price_df.empty:
        p = price_df.copy()
        p["date"] = pd.to_datetime(p["date"])
        drop_dup = [c for c in ("eu_unit_price_eur_t", "eu_china_share_pct", "eu_extra_tonnes") if c in df.columns]
        if drop_dup:
            df = df.drop(columns=drop_dup)
        df = df.merge(
            p[["date", "mineral", "eu_unit_price_eur_t", "eu_china_share_pct", "eu_extra_tonnes"]],
            on=["date", "mineral"],
            how="left",
        )
    else:
        df["eu_unit_price_eur_t"] = np.nan
        df["eu_china_share_pct"] = np.nan
        df["eu_extra_tonnes"] = np.nan

    records = []
    for mineral, g in df.groupby("mineral"):
        g = g.sort_values("date").reset_index(drop=True)
        for i in range(6, len(g) - 3):
            past6_vol = g.iloc[i - 6 : i]["eu_delivered_tonnes"].dropna()
            fut3_vol = g.iloc[i + 1 : i + 4]["eu_delivered_tonnes"].dropna()
            past6_pr = g.iloc[i - 6 : i]["eu_unit_price_eur_t"].dropna()
            fut4_pr = g.iloc[i + 1 : min(len(g), i + 5)]["eu_unit_price_eur_t"].dropna()
            if len(past6_vol) < 4 or len(fut3_vol) < 2:
                continue

            base_vol = float(past6_vol.mean())
            fut_vol = float(fut3_vol.mean())
            vol_chg = ((fut_vol - base_vol) / base_vol) if base_vol > 0 else 0.0
            y_vol = int(vol_chg <= -0.20)

            price_chg = 0.0
            y_price = 0
            fut3_pr = g.iloc[i + 1 : i + 4]["eu_unit_price_eur_t"].dropna()
            if len(past6_pr) >= 3 and len(fut3_pr) >= 2:
                base_pr = float(past6_pr.median())
                fut_med_pr = float(fut3_pr.median())
                if base_pr > 0:
                    price_chg = (fut_med_pr - base_pr) / base_pr
                    y_price = int(price_chg >= 0.25)

            y_any = int(y_vol == 1 or y_price == 1)
            row = g.iloc[i]
            rec = {
                "date": row["date"],
                "year": int(pd.Timestamp(row["date"]).year),
                "mineral": str(mineral),
                "y_any_shock": y_any,
                "y_vol_drop": y_vol,
                "y_price_spike": y_price,
                "vol_chg_pct": round(100.0 * vol_chg, 1),
                "price_chg_pct": round(100.0 * price_chg, 1),
            }
            for col, _, _ in FEATURE_SPECS:
                v = row.get(col, 0.0)
                rec[col] = float(v) if pd.notna(v) else 0.0
            records.append(rec)

    return pd.DataFrame(records).sort_values(["date", "mineral"]).reset_index(drop=True)


def _gini(y: np.ndarray) -> float:
    n = len(y)
    if n == 0:
        return 0.0
    p = float(np.mean(y))
    return 1.0 - p * p - (1.0 - p) * (1.0 - p)


def _fit_cart_node(
    df_sub: pd.DataFrame,
    feature_cols: list[str],
    depth: int,
    max_depth: int,
    min_samples_leaf: int,
    node_id_box: list[int],
    conditions: list[str],
) -> dict:
    nid = node_id_box[0]
    node_id_box[0] += 1

    n = len(df_sub)
    y_any = df_sub["y_any_shock"].values.astype(int)
    y_vol = df_sub["y_vol_drop"].values.astype(int)
    y_pr = df_sub["y_price_spike"].values.astype(int)

    k_any = int(y_any.sum())
    k_vol = int(y_vol.sum())
    k_pr = int(y_pr.sum())
    p_any = round(100.0 * k_any / max(1, n), 1)
    p_vol = round(100.0 * k_vol / max(1, n), 1)
    p_pr = round(100.0 * k_pr / max(1, n), 1)
    med_vol = round(float(df_sub["vol_chg_pct"].median()), 1) if n > 0 else 0.0
    med_pr = round(float(df_sub["price_chg_pct"].median()), 1) if n > 0 else 0.0

    if p_any < 45.0:
        dom_impact = "Risque Modéré / Calme"
    elif p_vol >= 40.0 and p_pr >= 40.0:
        dom_impact = "Double Choc (Volume + Prix €/t)"
    elif p_pr >= p_vol + 10.0:
        dom_impact = "Tension Prix (€/t) dominante"
    elif p_vol >= p_pr + 10.0:
        dom_impact = "Contraction Volume (t) dominante"
    else:
        dom_impact = "Choc Mixte (Volume & Prix)"

    leaf_payload = {
        "id": nid,
        "is_leaf": True,
        "depth": depth,
        "n_samples": n,
        "k_any": k_any,
        "p_any_pct": p_any,
        "k_vol": k_vol,
        "p_vol_pct": p_vol,
        "k_price": k_pr,
        "p_price_pct": p_pr,
        "median_vol_chg_pct": med_vol,
        "median_price_chg_pct": med_pr,
        "dominant_impact": dom_impact,
        "rule_text": ("SI " + " ET ".join(conditions)) if conditions else "Population globale",
    }

    base_gini = _gini(y_any)
    if depth >= max_depth or n < 2 * min_samples_leaf or base_gini < 0.08:
        return leaf_payload

    best_gain = 0.0
    best_split = None
    spec_map = {c: (lbl, unit) for c, lbl, unit in FEATURE_SPECS}

    for col in feature_cols:
        vals = df_sub[col].values.astype(float)
        uniq = np.unique(vals)
        if len(uniq) < 2:
            continue
        # Seuils candidats propres (milieux ou quantiles lisibles)
        cand_thresholds = (uniq[:-1] + uniq[1:]) / 2.0
        if len(cand_thresholds) > 16:
            cand_thresholds = np.quantile(uniq, np.linspace(0.15, 0.85, 14))
        for thr in np.unique(np.round(cand_thresholds, 2)):
            left_mask = vals < thr
            nl = int(left_mask.sum())
            nr = n - nl
            if nl < min_samples_leaf or nr < min_samples_leaf:
                continue
            g_split = (nl / n) * _gini(y_any[left_mask]) + (nr / n) * _gini(y_any[~left_mask])
            gain = base_gini - g_split
            if gain > best_gain + 1e-4:
                best_gain = gain
                best_split = (col, float(thr), left_mask)

    if best_split is None or best_gain < 0.012:
        return leaf_payload

    col, thr, left_mask = best_split
    lbl, unit = spec_map[col]
    thr_fmt = f"{thr:.1f}" if thr < 10 else f"{thr:.0f}"
    left_cond = f"{lbl} < {thr_fmt}{unit}"
    right_cond = f"{lbl} >= {thr_fmt}{unit}"

    left_child = _fit_cart_node(df_sub[left_mask], feature_cols, depth + 1, max_depth, min_samples_leaf, node_id_box, conditions + [left_cond])
    right_child = _fit_cart_node(df_sub[~left_mask], feature_cols, depth + 1, max_depth, min_samples_leaf, node_id_box, conditions + [right_cond])

    return {
        "id": nid,
        "is_leaf": False,
        "depth": depth,
        "feature": col,
        "feature_label": lbl,
        "unit": unit,
        "threshold": round(thr, 2),
        "threshold_display": f"{thr_fmt}{unit}",
        "gini_gain": round(best_gain, 4),
        "n_samples": n,
        "p_any_pct": p_any,
        "p_vol_pct": p_vol,
        "p_price_pct": p_pr,
        "left": left_child,
        "right": right_child,
    }


def predict_cart_row(tree: dict, row: dict) -> tuple[dict, list[int]]:
    """Suit l'arbre pour une observation donnée et retourne `(feuille_terminale, liste_ids_chemin)`."""
    node = tree
    path = [int(node["id"])]
    while not node.get("is_leaf", True):
        feat = node["feature"]
        val = float(row.get(feat, 0.0) or 0.0)
        node = node["left"] if val < float(node["threshold"]) else node["right"]
        path.append(int(node["id"]))
    return node, path


def _roc_auc_binary(y_true: np.ndarray, y_score: np.ndarray) -> float:
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return 0.5
    # Calcul exact de la statistique Mann-Whitney U
    wins = 0.0
    for p in pos:
        wins += float(np.sum(p > neg)) + 0.5 * float(np.sum(p == neg))
    return round(wins / (len(pos) * len(neg)), 3)


def fit_and_validate_cart(
    fused: pd.DataFrame,
    price_df: pd.DataFrame,
    max_depth: int = 3,
    min_samples_leaf: int = 14,
) -> dict:
    """Entraîne l'arbre de décision interprétable CART et l'évalue en walk-forward temporel strict."""
    ds = build_supervised_shock_dataset(fused, price_df)
    feature_cols = ["global_risk_score_100", "energy_stress_score", "sat_stress_score", "press_stress_score"]
    if ds.empty or len(ds) < 30:
        return {"status": "insufficient_data", "tree": None, "walkforward": {}}

    # 1. Validation temporelle stricte Walk-Forward (train < année Y -> test année Y)
    oof_y = []
    oof_p = []
    fold_details = []
    for test_year in sorted(ds["year"].unique()):
        train_df = ds[ds["year"] < test_year]
        test_df = ds[ds["year"] == test_year]
        if len(train_df) < 45 or len(test_df) < 6:
            continue
        sub_tree = _fit_cart_node(train_df, feature_cols, 0, min(2, max_depth), max(12, min_samples_leaf), [0], [])
        preds_y = []
        for r in test_df.to_dict("records"):
            leaf, _ = predict_cart_row(sub_tree, r)
            preds_y.append(leaf["p_any_pct"] / 100.0)
        oof_y.extend(test_df["y_any_shock"].values.tolist())
        oof_p.extend(preds_y)
        fold_details.append({"year": int(test_year), "n_test": len(test_df), "actual_shock_rate_pct": round(100.0 * float(test_df["y_any_shock"].mean()), 1)})

    oof_y_arr = np.asarray(oof_y, dtype=int)
    oof_p_arr = np.asarray(oof_p, dtype=float)
    wf_auc = _roc_auc_binary(oof_y_arr, oof_p_arr) if len(oof_y_arr) > 0 else 0.5
    pred_bin = (oof_p_arr >= 0.60).astype(int)
    tp = int(((pred_bin == 1) & (oof_y_arr == 1)).sum())
    fp = int(((pred_bin == 1) & (oof_y_arr == 0)).sum())
    fn = int(((pred_bin == 0) & (oof_y_arr == 1)).sum())
    wf_prec = round(100.0 * tp / max(1, tp + fp), 1)
    wf_rec = round(100.0 * tp / max(1, tp + fn), 1)
    wf_acc = round(100.0 * float((pred_bin == oof_y_arr).mean()), 1) if len(oof_y_arr) else 0.0

    # 2. Arbre final interprétable entraîné sur tout l'historique observé (pour explication visuelle)
    final_tree = _fit_cart_node(ds, feature_cols, 0, max_depth, min_samples_leaf, [0], [])

    leaves = []
    def _collect(node: dict):
        if node.get("is_leaf"):
            leaves.append(node)
        else:
            _collect(node["left"])
            _collect(node["right"])
    _collect(final_tree)

    base_any = round(100.0 * float(ds["y_any_shock"].mean()), 1)
    base_vol = round(100.0 * float(ds["y_vol_drop"].mean()), 1)
    base_pr = round(100.0 * float(ds["y_price_spike"].mean()), 1)
    max_leaf_p = max((lf["p_any_pct"] for lf in leaves), default=base_any)

    return {
        "status": "ok_cart",
        "target_definition": "Choc Aval Acheteur sur [t+1..t+3] = Contraction volume moyen UE >= 20 % OU Flambée prix médian €/t >= +25 % (vs 6 mois précédents, Eurostat Comext 2019–2026).",
        "n_total": int(len(ds)),
        "base_rates": {
            "any_shock_pct": base_any,
            "vol_drop_pct": base_vol,
            "price_spike_pct": base_pr,
        },
        "max_leaf_prob_pct": max_leaf_p,
        "top_leaf_lift": round(max_leaf_p / max(1.0, base_any), 2),
        "walkforward": {
            "n_oof_months": int(len(oof_y_arr)),
            "roc_auc": wf_auc,
            "accuracy_pct": wf_acc,
            "precision_high_risk_pct": wf_prec,
            "recall_pct": wf_rec,
            "folds": fold_details,
        },
        "tree": final_tree,
        "leaves": sorted(leaves, key=lambda x: x["p_any_pct"], reverse=True),
    }
