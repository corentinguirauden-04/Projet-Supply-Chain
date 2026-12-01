from __future__ import annotations

import json
import time
from pathlib import Path
import pandas as pd

try:
    import requests as _requests
except ImportError:
    _requests = None

from ..geo import haversine_km
from ..facilities import infer_grid_operator

BASE_URL = "https://api.climatetrace.org/v7"
DOC_URL = "https://api.climatetrace.org/v7/docs/index.html"

# Correspondance GADM niveau 1 Chine (CHN.<idx>_1) ou noms sous-nationaux vers provinces.
_GADM_CHN_PROVINCE_HINTS: dict[str, str] = {
    "CHN.1_1": "Anhui", "CHN.2_1": "Beijing", "CHN.3_1": "Chongqing", "CHN.4_1": "Fujian",
    "CHN.5_1": "Gansu", "CHN.6_1": "Guangdong", "CHN.7_1": "Guangxi", "CHN.8_1": "Guizhou",
    "CHN.9_1": "Hainan", "CHN.10_1": "Hebei", "CHN.11_1": "Heilongjiang", "CHN.12_1": "Henan",
    "CHN.13_1": "Hubei", "CHN.14_1": "Hunan", "CHN.15_1": "Inner Mongolia", "CHN.16_1": "Jiangsu",
    "CHN.17_1": "Jiangxi", "CHN.18_1": "Jilin", "CHN.19_1": "Liaoning", "CHN.20_1": "Ningxia",
    "CHN.21_1": "Qinghai", "CHN.22_1": "Shaanxi", "CHN.23_1": "Shandong", "CHN.24_1": "Shanghai",
    "CHN.25_1": "Shanxi", "CHN.26_1": "Sichuan", "CHN.27_1": "Tianjin", "CHN.28_1": "Tibet",
    "CHN.29_1": "Xinjiang", "CHN.30_1": "Yunnan", "CHN.31_1": "Zhejiang",
}


def _extract_asset_province(asset: dict) -> str:
    for key in ("province", "state", "subnational", "admin1"):
        val = asset.get(key)
        if val and str(val).strip():
            return str(val).strip()
    gadm = str(asset.get("gadmId") or asset.get("gadm_id") or "")
    for prefix, prov in _GADM_CHN_PROVINCE_HINTS.items():
        if gadm.startswith(prefix):
            return prov
    return ""


class ClimateTraceClient:
    """Client mince pour l'API publique Climate TRACE v7 (beta)."""

    def __init__(self, base_url: str = BASE_URL, gas: str = "co2e_100yr",
                 timeout: int = 60, pause_s: float = 0.25):
        self.base_url = base_url.rstrip("/")
        self.gas = gas
        self.timeout = timeout
        self.pause_s = pause_s
        if _requests is None:
            raise RuntimeError("Installer requests pour interroger Climate TRACE : pip install requests")
        self.session = _requests.Session()
        self.session.headers.update({"User-Agent": "ENPC-Tungsten-Energy-Pipeline/0.2 research"})

    @staticmethod
    def _extract_list(payload):
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("data", "sources", "results", "items"):
                if isinstance(payload.get(key), list):
                    return payload[key]
        raise ValueError("Réponse API Climate TRACE non reconnue : liste d'actifs introuvable.")

    def get_china_power_assets(self, year: int = 2026, page_size: int = 100,
                               max_pages: int = 100) -> list[dict]:
        assets: list[dict] = []
        for page in range(max_pages):
            params = {
                "year": year, "gas": self.gas, "sectors": "power", "gadmId": "CHN",
                "limit": page_size, "offset": page * page_size,
            }
            response = self.session.get(f"{self.base_url}/sources", params=params, timeout=self.timeout)
            response.raise_for_status()
            batch = self._extract_list(response.json())
            if not batch:
                break
            assets.extend(batch)
            if len(batch) < page_size:
                break
            time.sleep(self.pause_s)
        return assets

    def get_asset_monthly(self, source_id: int | str,
                          start: str = "2021-01-01", end: str = "2026-10-31") -> dict:
        params = {"start": start, "end": end, "timeGranularity": "month", "gas": self.gas}
        response = self.session.get(f"{self.base_url}/sources/{source_id}", params=params, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError(f"Réponse mensuelle Climate TRACE non reconnue pour l'actif {source_id}.")
        return payload


def filter_near_facilities(
    assets: list[dict],
    facilities: pd.DataFrame,
    radius_km: float = 150,
    same_grid_only: bool = True,
) -> pd.DataFrame:
    rows = []
    for asset in assets:
        centroid = asset.get("centroid") or {}
        lat, lon = centroid.get("latitude"), centroid.get("longitude")
        if lat is None or lon is None:
            continue
        asset_province = _extract_asset_province(asset)
        asset_grid = infer_grid_operator(asset_province, "China") if asset_province else "UNKNOWN"
        for facility in facilities.to_dict("records"):
            fac_prov = str(facility.get("province", "") or "").strip()
            fac_grid = str(facility.get("grid_operator") or infer_grid_operator(fac_prov, facility.get("country", "China")))
            cross_grid = (
                fac_grid not in {"UNKNOWN", "NON_CHN"}
                and asset_grid not in {"UNKNOWN", "NON_CHN"}
                and fac_grid != asset_grid
            )
            if same_grid_only and cross_grid:
                continue
            distance = haversine_km(facility.get("latitude"), facility.get("longitude"), lat, lon)
            if pd.notna(distance) and distance <= radius_km:
                same_prov = bool(fac_prov and asset_province and fac_prov.lower() == asset_province.lower())
                rows.append({
                    "facility_id": facility.get("facility_id"),
                    "facility_name": facility.get("facility_name"),
                    "mineral": facility.get("mineral", "Tungsten"),
                    "province": fac_prov,
                    "facility_grid_operator": fac_grid,
                    "facility_stage": facility.get("facility_stage", ""),
                    "facility_coordinate_precision": facility.get("coordinate_precision", ""),
                    "ct_source_id": str(asset.get("id")),
                    "power_asset_name": asset.get("name"),
                    "power_asset_province": asset_province,
                    "power_asset_grid_operator": asset_grid,
                    "same_province": same_prov,
                    "cross_grid_warning": cross_grid,
                    "latitude": lat, "longitude": lon,
                    "distance_km": round(distance, 2),
                    "sector": asset.get("sector"), "subsector": asset.get("subsector"),
                    "asset_type": asset.get("assetType"), "fuel_type": asset.get("sourceType"),
                    "capacity": asset.get("capacity"), "capacity_units": asset.get("capacityUnits"),
                    "annual_activity": asset.get("activity"), "annual_activity_units": asset.get("activityUnits"),
                    "annual_capacity_factor": asset.get("capacityFactor"),
                    "annual_emissions_quantity": asset.get("emissionsQuantity"),
                    "emissions_gas": asset.get("gas"),
                    "source": "Climate TRACE API v7", "source_url": DOC_URL,
                    "interpretation": "Actif émetteur du secteur power à proximité (filtré par opérateur réseau si connu); ne prouve pas une alimentation directe.",
                })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.sort_values(["facility_id", "distance_km"]).drop_duplicates(
        ["facility_id", "ct_source_id"]
    ).reset_index(drop=True)


def _monthly_emissions_rows(payload: dict, source_id: str) -> list[dict]:
    """Extrait uniquement les émissions mensuelles; n'invente pas de série de MWh."""
    entries = payload.get("emissions") or payload.get("timeseries") or payload.get("data") or []
    if isinstance(entries, dict):
        entries = entries.get("emissions", entries.get("timeseries", []))
    rows = []
    for entry in entries if isinstance(entries, list) else []:
        year = entry.get("year")
        month = entry.get("month")
        if year is None or month is None:
            continue
        date = pd.to_datetime({"year": int(year), "month": int(month), "day": 1}, errors="coerce")
        if pd.isna(date):
            continue
        qty = entry.get("emissionsQuantity", entry.get("emissions_quantity"))
        rows.append({
            "ct_source_id": str(source_id), "date": date,
            "emissions_quantity": pd.to_numeric(qty, errors="coerce"),
            "emissions_unit": entry.get("emissionsUnits", entry.get("unit", "")),
            "gas": entry.get("gas", payload.get("gas", "co2e_100yr")),
            "source": "Climate TRACE API v7", "source_url": DOC_URL,
            "data_type": "estimated_monthly_asset_emissions_not_generation",
        })
    return rows


def select_balanced_asset_ids(nearby: pd.DataFrame, max_assets: int = 150) -> list[str]:
    """Sélectionne les actifs en round-robin par rang de proximité intra-site.

    Évite que les clusters très denses (ex. Ganzhou) n'épuisent le quota `max_assets`
    au détriment des sites isolés (ex. Henan, Yunnan, Shaanxi).
    """
    if nearby.empty or "ct_source_id" not in nearby.columns:
        return []
    valid = nearby.dropna(subset=["ct_source_id"]).copy()
    if valid.empty:
        return []
    valid["ct_source_id"] = valid["ct_source_id"].astype(str)
    if "facility_id" in valid.columns:
        valid["_site_rank"] = valid.groupby("facility_id")["distance_km"].rank(method="first")
        valid = valid.sort_values(["_site_rank", "distance_km", "ct_source_id"])
    else:
        valid = valid.sort_values(["distance_km", "ct_source_id"])
    return valid["ct_source_id"].drop_duplicates().head(max_assets).tolist()


def fetch_nearby_asset_timeseries(client: ClimateTraceClient, nearby: pd.DataFrame,
                                  start: str, end: str, max_assets: int = 150,
                                  raw_dir: str | Path = "data/raw/climate_trace") -> pd.DataFrame:
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    if nearby.empty:
        return pd.DataFrame(columns=["ct_source_id", "date", "emissions_quantity", "emissions_unit", "gas"])
    ids = select_balanced_asset_ids(nearby, max_assets=max_assets)
    rows = []
    for source_id in ids:
        try:
            payload = client.get_asset_monthly(source_id, start=start, end=end)
            (raw_dir / f"asset_{source_id}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            rows.extend(_monthly_emissions_rows(payload, source_id))
            time.sleep(client.pause_s)
        except Exception as exc:
            (raw_dir / f"asset_{source_id}_ERROR.txt").write_text(str(exc), encoding="utf-8")
    return pd.DataFrame(rows).sort_values(["ct_source_id", "date"]).reset_index(drop=True) if rows else pd.DataFrame(
        columns=["ct_source_id", "date", "emissions_quantity", "emissions_unit", "gas", "source", "source_url", "data_type"]
    )


def list_to_json(assets: list[dict], path: str | Path):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(assets, ensure_ascii=False, indent=2), encoding="utf-8")
