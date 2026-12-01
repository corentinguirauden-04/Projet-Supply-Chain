from __future__ import annotations

from pathlib import Path
from typing import Iterable
import pandas as pd

# Opérateurs de réseau électrique en Chine continentale par province.
# Crucial pour éviter d'apparier une mine State Grid (Jiangxi/Hunan) avec une centrale
# China Southern Power Grid (Guangdong/Guangxi) de l'autre côté de la frontière provinciale.
CHINA_GRID_OPERATOR_BY_PROVINCE: dict[str, str] = {
    # China Southern Power Grid (CSG / 南方电网)
    "guangdong": "CSG",
    "guangxi": "CSG",
    "yunnan": "CSG",
    "guizhou": "CSG",
    "hainan": "CSG",
    # Inner Mongolia Power Group (蒙西电网 — Baotou / Bayan Obo) / SGCC Est
    "inner mongolia": "IMPG",
    "nei mongol": "IMPG",
    # State Grid Corporation of China (SGCC / 国家电网)
    "jiangxi": "SGCC",
    "hunan": "SGCC",
    "fujian": "SGCC",
    "henan": "SGCC",
    "shaanxi": "SGCC",
    "shanxi": "SGCC",
    "anhui": "SGCC",
    "jiangsu": "SGCC",
    "shandong": "SGCC",
    "sichuan": "SGCC",
    "hebei": "SGCC",
    "jilin": "SGCC",
    "liaoning": "SGCC",
    "heilongjiang": "SGCC",
    "xinjiang": "SGCC",
    "qinghai": "SGCC",
    "ningxia": "SGCC",
    "gansu": "SGCC",
    "hubei": "SGCC",
    "zhejiang": "SGCC",
    "chongqing": "SGCC",
    "beijing": "SGCC",
    "tianjin": "SGCC",
    "shanghai": "SGCC",
    "tibet": "SGCC",
    "xizang": "SGCC",
}


def infer_grid_operator(province: str, country: str = "China") -> str:
    if str(country).strip().lower() not in {"china", "chn", "prc", "people's republic of china", ""}:
        return "NON_CHN"
    key = str(province).strip().lower()
    return CHINA_GRID_OPERATOR_BY_PROVINCE.get(key, "UNKNOWN")


def classify_coordinate_quality(precision_text: str) -> str:
    """Classe la précision géométrique sans écraser les polygones ou points déjà vérifiés."""
    value = str(precision_text or "").strip().lower()
    if any(token in value for token in ("verified_polygon", "exact polygon", "footprint verified", "maus polygon")):
        return "verified_polygon"
    if any(token in value for token in ("verified_point", "exact plant", "plant gate", "verified gate")):
        return "verified_point"
    if any(token in value for token in ("approximate", "centroid", "locality", "district")):
        return "approximate"
    return "to_verify"


def _classify_site_role(stage_text: str) -> str:
    value = str(stage_text or "").strip().lower()
    if not value:
        return "unclassified"
    if "mine" in value and "concentrat" not in value:
        return "mine"
    if "beneficiation" in value or "concentrator" in value:
        return "concentrator"
    if "smelting" in value or "few" in value or "pidgeon" in value or "electrolytic" in value:
        return "smelter"
    if "refining" in value or "separation" in value or "oxide" in value:
        return "refinery_hydromet"
    return "processing_or_downstream"


def _normalize_facility_chunk(df: pd.DataFrame, default_origin: str, default_mineral: str = "Tungsten") -> pd.DataFrame:
    df = df.copy()
    rename_map = {}
    if "facility_id" not in df.columns and "id" in df.columns:
        rename_map["id"] = "facility_id"
    if "facility_name" not in df.columns and "facility" in df.columns:
        rename_map["facility"] = "facility_name"
    if "facility_stage" not in df.columns and "stage" in df.columns:
        rename_map["stage"] = "facility_stage"
    if "location_text" not in df.columns and "location" in df.columns:
        rename_map["location"] = "location_text"
    if "status" not in df.columns and "listed_status" in df.columns:
        rename_map["listed_status"] = "status"
    if rename_map:
        df = df.rename(columns=rename_map)
    if "facility_origin" not in df.columns:
        df["facility_origin"] = default_origin
    if "mineral" not in df.columns:
        df["mineral"] = default_mineral
    return df


def load_facilities(
    user_csv: str | Path,
    usgs_mines_csv: str | Path,
    include_user_inventory: bool = True,
    extra_csvs: Iterable[str | Path] | None = None,
) -> pd.DataFrame:
    """Fusionne l'inventaire utilisateur des usines, les mines pilotes USGS et d'éventuels inventaires complémentaires (ex. Magnésium)."""
    chunks = []
    if include_user_inventory:
        user = _normalize_facility_chunk(pd.read_csv(user_csv), default_origin="user_inventory", default_mineral="Tungsten")
        chunks.append(user)

    mines = _normalize_facility_chunk(
        pd.read_csv(usgs_mines_csv),
        default_origin="USGS OFR 2026-1018 pilot mines",
        default_mineral="Tungsten",
    )
    if "status" not in mines.columns:
        mines["status"] = "USGS mine pilot; verify latest operating status"
    if "coordinate_precision" not in mines.columns:
        mines["coordinate_precision"] = "USGS WGS84 point; verify footprint before raster extraction"
    chunks.append(mines)

    for extra_path in extra_csvs or []:
        p = Path(extra_path)
        if p.exists():
            chunks.append(_normalize_facility_chunk(pd.read_csv(p), default_origin=f"extra_inventory:{p.stem}"))

    df = pd.concat(chunks, ignore_index=True, sort=False)
    for column in ("latitude", "longitude"):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.dropna(subset=["latitude", "longitude"]).drop_duplicates(subset=["facility_id"]).copy()
    for column in ("facility_name", "province", "country", "location_text", "facility_stage", "coordinate_precision", "mineral"):
        if column not in df.columns:
            df[column] = ""
        df[column] = df[column].fillna("").astype(str).str.strip()

    # Si province est vide mais présente à la fin de location_text ("Wenxi, Shanxi"), l'extraire proprement.
    missing_prov = df["province"].eq("") & df["location_text"].str.contains(",")
    if missing_prov.any():
        df.loc[missing_prov, "province"] = (
            df.loc[missing_prov, "location_text"]
            .str.split(",")
            .str[-1]
            .str.replace(r"\(.*\)", "", regex=True)
            .str.strip()
        )

    df["site_role"] = df["facility_stage"].apply(_classify_site_role)
    df["coordinate_quality"] = df["coordinate_precision"].apply(classify_coordinate_quality)
    df["grid_operator"] = [
        infer_grid_operator(prov, country) for prov, country in zip(df["province"], df["country"])
    ]
    coord_key = df["latitude"].round(4).astype(str) + "," + df["longitude"].round(4).astype(str)
    counts = coord_key.map(coord_key.value_counts())
    df["shared_centroid_count"] = counts.astype(int)
    df["centroid_collision_warning"] = df["shared_centroid_count"] > 1
    df["source_url"] = df.get("source_url", pd.Series(index=df.index, dtype=object)).fillna("")
    return df.sort_values(["mineral", "province", "facility_name"]).reset_index(drop=True)

