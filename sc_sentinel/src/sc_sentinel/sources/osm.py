from __future__ import annotations

import pandas as pd


def _parse_capacity_mw(value):
    if not value:
        return float("nan")
    text = str(value).lower().replace(" ", "").replace(",", ".")
    try:
        if text.endswith("mw"):
            return float(text[:-2])
        if text.endswith("kw"):
            return float(text[:-2]) / 1000
        if text.endswith("gw"):
            return float(text[:-2]) * 1000
        return float(text)
    except ValueError:
        return float("nan")


def fetch_osm_power_assets(facilities: pd.DataFrame, radius_km: float = 100,
                           overpass_url: str = "https://overpass-api.de/api/interpreter",
                           timeout: int = 180) -> tuple[pd.DataFrame, dict]:
    """Découvre les centrales/générateurs OSM autour des installations fournies.

    Les centrales sont distinctes des sous-stations et lignes électriques. Les objets OSM
    sont des candidats à vérifier, pas un inventaire officiel exhaustif.
    """
    centres = facilities.dropna(subset=["latitude", "longitude"])[["latitude", "longitude"]].drop_duplicates()
    clauses = []
    for r in centres.itertuples(index=False):
        lat, lon = float(r.latitude), float(r.longitude)
        radius_m = int(radius_km * 1000)
        clauses.append(f'nwr(around:{radius_m},{lat:.6f},{lon:.6f})["power"~"^(plant|generator)$"];')
    if not clauses:
        return pd.DataFrame(), {"elements": []}
    import requests
    query = "[out:json][timeout:150];(\n" + "\n".join(clauses) + "\n);out center tags;"
    response = requests.post(
        overpass_url, data={"data": query}, timeout=timeout,
        headers={"User-Agent": "ENPC-Tungsten-Energy-Pipeline/0.2 (academic research; contact via project)"},
    )
    response.raise_for_status()
    payload = response.json()
    rows = []
    for element in payload.get("elements", []):
        tags = element.get("tags", {})
        centre = element.get("center", {})
        lat = element.get("lat", centre.get("lat"))
        lon = element.get("lon", centre.get("lon"))
        if lat is None or lon is None:
            continue
        rows.append({
            "power_asset_id": f"osm:{element.get('type')}:{element.get('id')}",
            "power_asset_name": tags.get("name") or tags.get("name:en") or f"OSM {element.get('type')} {element.get('id')}",
            "latitude": float(lat), "longitude": float(lon),
            "fuel_type": tags.get("plant:source") or tags.get("generator:source") or tags.get("fuel"),
            "capacity_mw": _parse_capacity_mw(tags.get("plant:output:electricity") or tags.get("generator:output:electricity")),
            "operator": tags.get("operator", ""),
            "osm_power_tag": tags.get("power", ""),
            "source": "OpenStreetMap / Overpass API",
            "source_url": f"https://www.openstreetmap.org/{element.get('type')}/{element.get('id')}",
            "coordinate_precision": "OSM feature geometry/centre; verify against imagery",
            "license": "Open Database License (ODbL)",
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.drop_duplicates("power_asset_id").reset_index(drop=True)
    return df, payload
