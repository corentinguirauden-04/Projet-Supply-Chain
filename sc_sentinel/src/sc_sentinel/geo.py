from __future__ import annotations

import math
import pandas as pd

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Distance géodésique approximative entre deux points WGS84, en km."""
    vals = [lat1, lon1, lat2, lon2]
    if any(pd.isna(v) for v in vals):
        return float("nan")
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlambda = math.radians(float(lon2) - float(lon1))
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))


def add_nearest_power_candidates(
    facilities: pd.DataFrame,
    power_assets: pd.DataFrame,
    max_radius_km: float = 150,
    same_grid_only: bool = False,
) -> pd.DataFrame:
    from .facilities import infer_grid_operator

    required_f = {"facility_id", "facility_name", "latitude", "longitude"}
    required_p = {"power_asset_id", "power_asset_name", "latitude", "longitude"}
    if not required_f.issubset(facilities.columns):
        raise ValueError(f"Colonnes manquantes facilities: {required_f - set(facilities.columns)}")
    if not required_p.issubset(power_assets.columns):
        raise ValueError(f"Colonnes manquantes power_assets: {required_p - set(power_assets.columns)}")
    rows = []
    for f in facilities.to_dict("records"):
        fac_prov = f.get("province", "") or ""
        fac_grid = f.get("grid_operator") or infer_grid_operator(fac_prov, f.get("country", "China"))
        for p in power_assets.to_dict("records"):
            p_prov = p.get("province", "") or ""
            p_grid = p.get("grid_operator") or (infer_grid_operator(p_prov, "China") if p_prov else "UNKNOWN")
            cross_grid = (
                fac_grid not in {"UNKNOWN", "NON_CHN"}
                and p_grid not in {"UNKNOWN", "NON_CHN"}
                and fac_grid != p_grid
            )
            if same_grid_only and cross_grid:
                continue
            distance = haversine_km(f.get("latitude"), f.get("longitude"), p.get("latitude"), p.get("longitude"))
            if pd.notna(distance) and distance <= max_radius_km:
                rows.append({
                    "facility_id": f["facility_id"], "facility_name": f["facility_name"],
                    "mineral": f.get("mineral", "Tungsten"),
                    "facility_stage": f.get("facility_stage", ""),
                    "facility_status": f.get("status", ""),
                    "province": fac_prov,
                    "facility_grid_operator": fac_grid,
                    "facility_coordinate_precision": f.get("coordinate_precision", ""),
                    "latitude": f.get("latitude"), "longitude": f.get("longitude"),
                    "power_asset_id": p["power_asset_id"], "power_asset_name": p["power_asset_name"],
                    "power_fuel_type": p.get("fuel_type", ""),
                    "power_capacity_mw": p.get("capacity_mw", float("nan")),
                    "power_operator": p.get("operator", ""),
                    "power_province": p_prov,
                    "power_grid_operator": p_grid,
                    "cross_grid_warning": cross_grid,
                    "power_source": p.get("source", ""),
                    "power_coordinate_precision": p.get("coordinate_precision", ""),
                    "power_latitude": p.get("latitude"), "power_longitude": p.get("longitude"),
                    "distance_km": round(distance, 2),
                    "distance_band": "0-25 km" if distance <= 25 else "25-50 km" if distance <= 50 else "50-100 km" if distance <= 100 else "100-150 km",
                    "interpretation": "Proximité géographique uniquement; ne prouve pas une relation d'alimentation électrique.",
                })
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=["facility_id", "facility_name", "power_asset_id", "distance_km", "distance_band"])
    return out.sort_values(["facility_id", "distance_km"]).reset_index(drop=True)


def write_points_geojson(data: pd.DataFrame, path: str, *, id_col: str, name_col: str,
                         properties: list[str] | None = None) -> None:
    """Écrit des points WGS84 GeoJSON sans dépendance SIG supplémentaire."""
    import json
    from pathlib import Path

    properties = properties or []
    features = []
    for row in data.to_dict("records"):
        lat, lon = row.get("latitude"), row.get("longitude")
        if pd.isna(lat) or pd.isna(lon):
            continue
        props = {"id": str(row.get(id_col, "")), "name": str(row.get(name_col, ""))}
        for key in properties:
            value = row.get(key)
            if pd.isna(value) if not isinstance(value, (list, dict)) else False:
                value = None
            if hasattr(value, "item"):
                value = value.item()
            props[key] = value
        features.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(lon), float(lat)]}, "properties": props})
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def write_proximity_geojson(nearby: pd.DataFrame, path: str) -> None:
    """Écrit des segments entre site industriel et centrale candidate pour QGIS."""
    import json
    from pathlib import Path

    features = []
    for row in nearby.to_dict("records"):
        values = [row.get("latitude"), row.get("longitude"), row.get("power_latitude"), row.get("power_longitude")]
        if any(pd.isna(value) for value in values):
            continue
        properties = {
            "facility_id": str(row.get("facility_id", "")),
            "facility_name": str(row.get("facility_name", "")),
            "power_asset_id": str(row.get("power_asset_id", "")),
            "power_asset_name": str(row.get("power_asset_name", "")),
            "distance_km": float(row.get("distance_km", 0)),
            "power_source": str(row.get("power_source", "")),
            "interpretation": "Proximité seulement; connexion électrique non établie.",
        }
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[float(values[1]), float(values[0])], [float(values[3]), float(values[2])]]},
            "properties": properties,
        })
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=2), encoding="utf-8")
