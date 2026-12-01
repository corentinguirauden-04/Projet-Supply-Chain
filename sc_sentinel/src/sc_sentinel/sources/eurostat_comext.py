from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd

# Codes CN8 officiels Eurostat Comext (DS-045409) pour le tungstène, le magnésium et les terres rares.
# 100 % gratuit et sans clé API.
EUROSTAT_CN8_CRITICAL_PRODUCTS: dict[str, tuple[str, str]] = {
    "28418000": ("EU27_import_APT_tungstates_CN8_28418000", "Tungsten"),
    "72028000": ("EU27_import_ferrotungsten_CN8_72028000", "Tungsten"),
    "81011000": ("EU27_import_tungsten_powders_CN8_81011000", "Tungsten"),
    "81041100": ("EU27_import_magnesium_unwrought_998_CN8_81041100", "Magnesium"),
    "81041900": ("EU27_import_magnesium_unwrought_other_CN8_81041900", "Magnesium"),
    "284690": ("EU27_import_REE_compounds_incl_Dy_HS6_284690", "Dysprosium"),
    "280530": ("EU27_import_REE_metals_incl_Dy_HS6_280530", "Dysprosium"),
}

COMEXT_JSONSTAT_BASE = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/ds-045409"
COMEXT_SDMX_CSV_BASE = "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/ds-045409"
COMEXT_DOC_URL = "https://ec.europa.eu/eurostat/web/international-trade-in-goods/database"
# Délai typique de publication Eurostat Comext (~45 jours après la fin du mois observé)
COMEXT_PUBLICATION_LAG_DAYS = 45


def _estimate_available_at(obs_dates: pd.Series) -> pd.Series:
    month_end = pd.to_datetime(obs_dates) + pd.offsets.MonthEnd(0)
    return month_end + pd.Timedelta(days=COMEXT_PUBLICATION_LAG_DAYS)


def parse_eurostat_sdmx_csv(csv_path_or_buf, default_partner: str = "CN", default_reporter: str = "EU27_2020") -> pd.DataFrame:
    """Convertit un export SDMX-CSV d'Eurostat Comext (`ds-045409`, `QUANTITY_IN_100KG`) en tonnes mensuelles."""
    cols = [
        "date", "region", "metric", "mineral", "value", "unit", "data_level",
        "available_at", "source", "source_url", "quality_note",
    ]
    raw = pd.read_csv(csv_path_or_buf)
    if raw.empty:
        return pd.DataFrame(columns=cols)
    cmap = {str(c).strip().lower(): c for c in raw.columns}
    time_col = cmap.get("time_period") or cmap.get("period")
    val_col = cmap.get("obs_value") or cmap.get("value")
    prod_col = cmap.get("product")
    part_col = cmap.get("partner")
    rep_col = cmap.get("reporter")
    if not (time_col and val_col and prod_col):
        raise ValueError(f"Colonnes SDMX-CSV Comext non reconnues : {list(raw.columns)}")

    dates = pd.to_datetime(raw[time_col].astype(str).str.replace("M", "-"), errors="coerce").dt.to_period("M").dt.to_timestamp()
    vals_100kg = pd.to_numeric(raw[val_col], errors="coerce")
    prods = raw[prod_col].astype(str).str.strip()
    partners = raw[part_col].astype(str).str.strip() if part_col else pd.Series(default_partner, index=raw.index)
    reporters = raw[rep_col].astype(str).str.strip() if rep_col else pd.Series(default_reporter, index=raw.index)

    rows = []
    for dt, v100, code, part, rep in zip(dates, vals_100kg, prods, partners, reporters):
        if pd.isna(dt) or pd.isna(v100):
            continue
        metric_name, mineral = EUROSTAT_CN8_CRITICAL_PRODUCTS.get(code, (f"EU27_import_CN8_{code}", "Unknown"))
        rows.append({
            "date": dt,
            "region": "EU27_from_China" if part.upper() == "CN" else f"{rep}_from_{part}",
            "metric": metric_name,
            "mineral": mineral,
            "value": float(v100) / 10.0,
            "unit": "t (metric tonnes, converted from 100kg)",
            "data_level": "trade_proxy",
            "source": f"Eurostat Comext DS-045409 ({rep} <- {part})",
            "source_url": COMEXT_DOC_URL,
            "quality_note": "Importations douanières UE (proxy aval ≠ production minière; inclut délai maritime ~30-45j).",
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["available_at"] = _estimate_available_at(df["date"])
    return df[cols].sort_values(["metric", "date"]).reset_index(drop=True)


def parse_eurostat_jsonstat(payload: dict, product_code: str, partner: str = "CN", reporter: str = "EU27_2020") -> pd.DataFrame:
    """Convertit une réponse JSON-stat Eurostat Comext (QUANTITY_IN_100KG) en tonnes métriques mensuelles."""
    cols = [
        "date", "region", "metric", "mineral", "value", "unit", "data_level",
        "available_at", "source", "source_url", "quality_note",
    ]
    values = payload.get("value") or {}
    dims = payload.get("dimension") or {}
    time_cat = ((dims.get("time") or {}).get("category") or {}).get("index") or {}
    if not values or not time_cat:
        return pd.DataFrame(columns=cols)

    metric_name, mineral = EUROSTAT_CN8_CRITICAL_PRODUCTS.get(
        product_code, (f"EU27_import_CN8_{product_code}", "Unknown")
    )
    # En requête unitaire filtrée (1 reporter, 1 partner, 1 product, 1 flow, 1 indicator),
    # l'indice aplati JSON-stat correspond directement à l'indice de la dimension temporelle `time`.
    idx_to_period = {int(idx): str(period) for period, idx in time_cat.items()}
    rows = []
    for flat_idx_str, raw_val in values.items():
        if raw_val is None:
            continue
        period_str = idx_to_period.get(int(flat_idx_str))
        if not period_str:
            continue
        # Format Eurostat mensuel : "2021-09" ou "2021M09"
        norm_period = period_str.replace("M", "-")
        dt = pd.to_datetime(norm_period, errors="coerce")
        if pd.isna(dt):
            continue
        dt = dt.to_period("M").to_timestamp()
        # QUANTITY_IN_100KG -> division par 10 pour obtenir des tonnes métriques (t)
        tonnes = float(raw_val) / 10.0
        rows.append({
            "date": dt,
            "region": "EU27_from_China" if partner.upper() == "CN" else f"{reporter}_from_{partner}",
            "metric": metric_name,
            "mineral": mineral,
            "value": tonnes,
            "unit": "t (metric tonnes, converted from 100kg)",
            "data_level": "trade_proxy",
            "source": f"Eurostat Comext DS-045409 ({reporter} <- {partner})",
            "source_url": COMEXT_DOC_URL,
            "quality_note": "Importations douanières UE (proxy aval ≠ production minière; inclut délai maritime ~30-45j).",
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["available_at"] = _estimate_available_at(df["date"])
    return df[cols].sort_values(["metric", "date"]).reset_index(drop=True)


def fetch_eurostat_eu_imports_from_china(
    product_codes: tuple[str, ...] = tuple(EUROSTAT_CN8_CRITICAL_PRODUCTS.keys()),
    start_year: int = 2019,
    reporter: str = "EU27_2020",
    partner: str = "CN",
    raw_dir: str | Path = "data/raw/eurostat",
    timeout: int = 90,
) -> pd.DataFrame:
    """Télécharge gratuitement les importations mensuelles UE-27 depuis la Chine via l'API SDMX-2.1 Eurostat Comext."""
    import io
    raw_path = Path(raw_dir)
    raw_path.mkdir(parents=True, exist_ok=True)
    prod_key = "+".join(product_codes)
    sdmx_key = f"M.{reporter}.{partner}.{prod_key}.1.QUANTITY_IN_100KG"
    url = f"{COMEXT_SDMX_CSV_BASE}/{sdmx_key}?format=SDMX-CSV&startPeriod={int(start_year)}-01"
    req = Request(url, headers={"User-Agent": "ENPC-SC-Sentinel/0.3 academic-research", "Accept": "text/csv, */*"})
    with urlopen(req, timeout=timeout) as resp:
        raw_bytes = resp.read()
    target_raw = raw_path / f"comext_{reporter}_{partner}_critical_minerals_{start_year}.csv"
    target_raw.write_bytes(raw_bytes)
    return parse_eurostat_sdmx_csv(io.BytesIO(raw_bytes), default_partner=partner, default_reporter=reporter)
