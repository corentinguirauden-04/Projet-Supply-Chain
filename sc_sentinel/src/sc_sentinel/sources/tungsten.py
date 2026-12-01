from __future__ import annotations

from pathlib import Path
import pandas as pd

REQUIRED = {"date", "region", "metric", "value", "unit", "data_level", "source"}
ALLOWED_LEVELS = {"mine", "facility", "province", "national", "trade_proxy"}


def load_tungsten_production(path: str | Path) -> pd.DataFrame:
    """Charge des observations mensuelles de production ou de commerce (proxy)."""
    data = pd.read_csv(path)
    missing = REQUIRED - set(data.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes dans la série tungstène : {sorted(missing)}")
    if data.empty:
        return data
    data["date"] = pd.to_datetime(data["date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    data["value"] = pd.to_numeric(data["value"], errors="coerce")
    for column in ("region", "metric", "unit", "data_level", "source"):
        data[column] = data[column].astype(str).str.strip()
    invalid = sorted(set(data.data_level.str.lower()) - ALLOWED_LEVELS)
    if invalid:
        raise ValueError(f"data_level invalide(s) {invalid}; valeurs acceptées : {sorted(ALLOWED_LEVELS)}")
    if "source_url" not in data:
        data["source_url"] = ""
    if "quality_note" not in data:
        data["quality_note"] = ""
    if "available_at" in data.columns:
        data["available_at"] = pd.to_datetime(data["available_at"], errors="coerce")
    data = data.dropna(subset=["date", "value", "region"])
    duplicate_key = ["date", "region", "metric", "unit", "data_level", "source"]
    if data.duplicated(duplicate_key).any():
        raise ValueError(
            "Plusieurs lignes existent pour une même date/zone/produit/source. Agréger ou distinguer les catégories avant analyse."
        )
    return data.sort_values(["data_level", "region", "metric", "date"]).reset_index(drop=True)
