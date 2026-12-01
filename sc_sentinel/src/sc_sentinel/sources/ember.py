from __future__ import annotations

from pathlib import Path
import re
import pandas as pd

DEFAULT_URL = "https://files.ember-energy.org/public-downloads/generation/outputs/release_chn_subnational_generation_monthly.csv"
SOURCE_URL = "https://ember-energy.org/data/china-electricity-data/"


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _pick(columns, aliases: tuple[str, ...], contains: bool = False):
    mapping = {_norm(c): c for c in columns}
    for alias in aliases:
        if alias in mapping:
            return mapping[alias]
    if contains:
        for alias in aliases:
            for normalized, original in mapping.items():
                if alias in normalized:
                    return original
    return None


def download_china_monthly(url: str = DEFAULT_URL,
                           output_path: str | Path = "data/raw/ember/china_monthly_electricity.csv") -> pd.DataFrame:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import requests
        response = requests.get(url, timeout=120, headers={"User-Agent": "ENPC-Tungsten-Energy-Pipeline/0.2 research"})
        response.raise_for_status()
        content = response.content
    except ImportError:
        from urllib.request import Request, urlopen
        req = Request(url, headers={"User-Agent": "ENPC-Tungsten-Energy-Pipeline/0.2 research"})
        with urlopen(req, timeout=120) as resp:
            content = resp.read()
    output_path.write_bytes(content)
    return normalize_ember_csv(output_path)


def normalize_ember_csv(path: str | Path) -> pd.DataFrame:
    """Normalise les formats Ember mensuels Chine (large ou long) en lignes par source/province/mois."""
    raw = pd.read_csv(path)
    if raw.empty:
        raise ValueError("Le CSV Ember est vide.")

    area_col = _pick(raw.columns, ("province", "area", "region", "geography", "subnationalarea"))
    date_col = _pick(raw.columns, ("date", "month", "period"))
    year_col = _pick(raw.columns, ("year",))
    month_col = _pick(raw.columns, ("monthnumber", "monthnum", "monthindex", "month"))
    agg_flag_col = _pick(raw.columns, ("isaggregatedsource", "isaggregate", "aggregated"))
    category_col = _pick(raw.columns, ("category",))
    variable_col = _pick(raw.columns, ("variable", "metric"))
    source_col = _pick(raw.columns, ("electricitysource", "fueltype", "fuel", "source"))
    generation_col = _pick(raw.columns, ("generationtwh", "generationtwhvalue", "generation"), contains=True)
    value_col = _pick(raw.columns, ("value", "amount"))
    unit_col = _pick(raw.columns, ("unit", "units"))

    # Format long Ember historique (Category="Electricity generation", Subcategory="Fuel"/"Total", Variable="Coal"/"Hydro", Value=...)
    # Attention : filtrer sur Category (et non Variable) pour ne jamais éliminer les filières Coal/Hydro/Wind/Solar !
    if generation_col is None and value_col and (category_col or variable_col):
        mask = pd.Series(True, index=raw.index)
        if category_col:
            mask &= raw[category_col].astype(str).str.contains("generation", case=False, na=False)
            if source_col is None and variable_col:
                source_col = variable_col
        elif variable_col:
            if source_col is not None:
                mask &= raw[variable_col].astype(str).str.contains("generation", case=False, na=False)
        if unit_col:
            unit_mask = raw[unit_col].astype(str).str.contains("twh", case=False, na=False)
            if unit_mask.any():
                mask &= unit_mask
        raw = raw.loc[mask].copy()
        generation_col = value_col

    if source_col is None:
        source_col = _pick(raw.columns, ("subcategory", "variable"))

    if area_col is None or generation_col is None:
        raise ValueError(
            "Schéma Ember non reconnu. Colonnes reçues : " + ", ".join(map(str, raw.columns.tolist()))
        )

    out = pd.DataFrame()
    out["province"] = raw[area_col].astype(str).str.strip()
    out["electricity_source"] = raw[source_col].astype(str).str.strip() if source_col else "Total / unspecified"
    out["generation_twh"] = pd.to_numeric(raw[generation_col], errors="coerce")
    if agg_flag_col:
        flag_str = raw[agg_flag_col].astype(str).str.strip().str.lower()
        out["is_aggregated_source"] = flag_str.isin({"true", "1", "yes", "t"})
    else:
        out["is_aggregated_source"] = out["electricity_source"].str.lower().isin({
            "total generation", "total", "generation total", "electricity generation",
            "clean", "fossil", "renewables", "net imports", "demand",
        })

    if date_col:
        dates = pd.to_datetime(raw[date_col], errors="coerce")
        # Accepte aussi YYYY-MM représenté comme texte ou YYYYMM numérique.
        if dates.isna().all() and year_col and month_col:
            dates = pd.to_datetime(
                {"year": pd.to_numeric(raw[year_col], errors="coerce"),
                 "month": pd.to_numeric(raw[month_col], errors="coerce"), "day": 1},
                errors="coerce",
            )
        out["date"] = dates.dt.to_period("M").dt.to_timestamp()
    elif year_col and month_col:
        out["date"] = pd.to_datetime(
            {"year": pd.to_numeric(raw[year_col], errors="coerce"),
             "month": pd.to_numeric(raw[month_col], errors="coerce"), "day": 1},
            errors="coerce",
        )
    else:
        raise ValueError("Colonne de date mensuelle introuvable dans le CSV Ember.")

    out["unit"] = raw[unit_col].astype(str) if unit_col else "TWh"
    out["source"] = "Ember China Electricity Data"
    out["source_url"] = SOURCE_URL
    out["frequency"] = "monthly"
    out["data_level"] = "province"
    # Les agrégats nationaux éventuels ("China", "China (total)", etc.) ne doivent jamais être interprétés comme des provinces.
    prov_lower = out["province"].str.lower().str.strip()
    is_non_province = (
        prov_lower.isin({"china", "china (total)", "people's republic of china", "world", "asia", "nan", "", "total"})
        | prov_lower.str.startswith("china (")
    )
    out = out[~is_non_province]
    out = out.dropna(subset=["date", "province", "generation_twh"])
    return out.sort_values(["province", "date", "electricity_source"]).reset_index(drop=True)


def make_province_totals(normalized: pd.DataFrame) -> pd.DataFrame:
    """Retourne un total mensuel par province sans additionner agrégats et lignes détaillées."""
    if normalized.empty:
        return pd.DataFrame(columns=["province", "date", "generation_twh", "electricity_source", "source", "source_url"])
    d = normalized.copy()
    source = d.electricity_source.astype(str).str.strip().str.lower()
    total_labels = {"total generation", "total", "generation total", "electricity generation"}
    total = d[source.isin(total_labels)].copy()
    if total.empty:
        if "is_aggregated_source" in d.columns:
            detail = d[~d["is_aggregated_source"].astype(bool)].copy()
        else:
            excluded = {
                "total generation", "total", "generation total", "electricity generation",
                "clean", "fossil", "renewables", "net imports", "demand", "imports", "exports",
            }
            detail = d[~source.isin(excluded)].copy()
        total = detail.groupby(["province", "date"], as_index=False).generation_twh.sum(min_count=1)
        total["electricity_source"] = "Total generation (calculated from detailed sources)"
        total["unit"] = "TWh"
        total["source"] = "Ember China Electricity Data; total calculated from fuel/source rows"
        total["source_url"] = SOURCE_URL
        total["data_level"] = "province"
        total["frequency"] = "monthly"
    else:
        total = total.drop_duplicates(["province", "date"])
    return total.sort_values(["province", "date"]).reset_index(drop=True)


def make_province_fuel_series(
    normalized: pd.DataFrame,
    fuels: tuple[str, ...] = ("hydro", "coal"),
) -> pd.DataFrame:
    """Extrait les séries mensuelles par filière clé (Hydro, Coal) et la part d'hydroélectricité (%).

    Essentiel pour détecter les sécheresses hydroélectriques du sud de la Chine (Jiangxi, Hunan,
    Yunnan, Sichuan, Fujian) masquées lorsque le charbon compense en génération totale.
    """
    cols = ["region", "date", "energy_value", "energy_metric", "energy_units", "energy_source"]
    if normalized.empty:
        return pd.DataFrame(columns=cols)
    d = normalized.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    d["generation_twh"] = pd.to_numeric(d["generation_twh"], errors="coerce")
    d["fuel_norm"] = d["electricity_source"].astype(str).str.strip().str.lower()
    chunks = []
    for fuel in fuels:
        f_key = fuel.strip().lower()
        sub = d[d["fuel_norm"] == f_key].dropna(subset=["province", "date", "generation_twh"])
        if sub.empty:
            continue
        agg = sub.groupby(["province", "date"], as_index=False)["generation_twh"].sum(min_count=1)
        chunks.append(pd.DataFrame({
            "region": agg["province"].astype(str).str.strip(),
            "date": agg["date"],
            "energy_value": agg["generation_twh"],
            "energy_metric": f"province_{f_key}_electricity_generation",
            "energy_units": "TWh/month",
            "energy_source": "Ember China Electricity Data",
        }))

    totals = make_province_totals(d)
    hydro = d[d["fuel_norm"] == "hydro"].groupby(["province", "date"], as_index=False)["generation_twh"].sum(min_count=1)
    if not totals.empty and not hydro.empty:
        merged = totals[["province", "date", "generation_twh"]].merge(
            hydro.rename(columns={"generation_twh": "hydro_twh"}),
            on=["province", "date"],
            how="inner",
        )
        valid = merged[merged["generation_twh"] > 0].copy()
        if not valid.empty:
            chunks.append(pd.DataFrame({
                "region": valid["province"].astype(str).str.strip(),
                "date": valid["date"],
                "energy_value": (valid["hydro_twh"] / valid["generation_twh"]) * 100.0,
                "energy_metric": "province_hydro_share_pct",
                "energy_units": "%",
                "energy_source": "Ember China Electricity Data (Hydro / Total)",
            }))

    if not chunks:
        return pd.DataFrame(columns=cols)
    return pd.concat(chunks, ignore_index=True).sort_values(["region", "energy_metric", "date"]).reset_index(drop=True)

