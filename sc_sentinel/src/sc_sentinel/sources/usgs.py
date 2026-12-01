from __future__ import annotations

from pathlib import Path
import re
import pandas as pd

USGS_SOURCE_URL = "https://doi.org/10.5066/P9HK2K8I"


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def list_gdb_layers(gdb_path: str | Path) -> pd.DataFrame:
    try:
        import pyogrio
    except ImportError as exc:
        raise RuntimeError("Installer les dépendances geo : pip install -e '.[geo]' ") from exc
    return pd.DataFrame(pyogrio.list_layers(str(gdb_path)), columns=["layer_name", "geometry_type"])


def load_usgs_power_layer(gdb_path: str | Path, layer: str | None = None) -> pd.DataFrame:
    """Lit la couche de centrales électriques du GDB USGS Chine.

    Utiliser `list-layers` pour connaître le nom exact de couche fourni dans la version téléchargée.
    """
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError("Installer les dépendances geo : pip install -e '.[geo]' ") from exc
    gdb_path = Path(gdb_path)
    if not gdb_path.exists():
        raise FileNotFoundError(f"Geodatabase USGS absente : {gdb_path}")
    if layer:
        selected_layer = layer
    else:
        layers = list_gdb_layers(gdb_path)
        candidates = [
            name for name in layers.layer_name.astype(str)
            if "power" in name.lower() and ("generat" in name.lower() or "electric" in name.lower() or "plant" in name.lower())
        ]
        if not candidates:
            raise ValueError(f"Couche de centrales non trouvée. Couches disponibles : {layers.layer_name.tolist()}")
        selected_layer = candidates[0]
    gdf = gpd.read_file(gdb_path, layer=selected_layer)
    if gdf.empty:
        return pd.DataFrame()
    if gdf.crs is not None and str(gdf.crs).upper() not in {"EPSG:4326", "OGC:CRS84"}:
        gdf = gdf.to_crs("EPSG:4326")
    # Les géométries peuvent être des points ou des polygones ; utiliser le point représentatif.
    point_geom = gdf.geometry.representative_point()
    columns = {_norm(c): c for c in gdf.columns}

    def pick(*aliases):
        for alias in aliases:
            if _norm(alias) in columns:
                return columns[_norm(alias)]
        for alias in aliases:
            for normalized, original in columns.items():
                if _norm(alias) in normalized:
                    return original
        return None

    name_col = pick("project name", "project", "facility name", "plant name", "name")
    cap_col = pick("installed capacity mw", "installed capacity", "capacity mw", "capacity megawatt", "instmw", "capacity")
    fuel_col = pick("fuel type", "fuel", "source type", "plant fuel")
    operator_col = pick("operator", "company", "owner")
    id_col = pick("id", "objectid", "fid")

    out = pd.DataFrame({
        "power_asset_id": gdf[id_col].astype(str) if id_col else [f"usgs:{i}" for i in range(len(gdf))],
        "power_asset_name": gdf[name_col].astype(str) if name_col else "USGS power generating facility",
        "latitude": point_geom.y.astype(float), "longitude": point_geom.x.astype(float),
        "fuel_type": gdf[fuel_col].astype(str) if fuel_col else "",
        "capacity_mw": pd.to_numeric(gdf[cap_col], errors="coerce") if cap_col else float("nan"),
        "operator": gdf[operator_col].astype(str) if operator_col else "",
        "source": "USGS China GIS data release (2023)",
        "source_url": USGS_SOURCE_URL,
        "coordinate_precision": "USGS feature geometry; verify vintage/status",
        "license": "CC0 1.0 Universal",
    })
    return out.dropna(subset=["latitude", "longitude"]).drop_duplicates("power_asset_id").reset_index(drop=True)


def load_usgs_transmission_layer(gdb_path: str | Path, layer: str | None = None):
    """Lit la couche optionnelle de lignes de transport électrique du GDB USGS Chine (2023)."""
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError("Installer les dépendances geo : pip install -e '.[geo]' ") from exc
    gdb_path = Path(gdb_path)
    if not gdb_path.exists():
        raise FileNotFoundError(f"Geodatabase USGS absente : {gdb_path}")
    if layer:
        selected_layer = layer
    else:
        layers = list_gdb_layers(gdb_path)
        candidates = [
            name for name in layers.layer_name.astype(str)
            if any(k in name.lower() for k in ("transmis", "power_line", "powerline", "grid", "electric_line"))
        ]
        if not candidates:
            return gpd.GeoDataFrame()
        selected_layer = candidates[0]
    gdf = gpd.read_file(gdb_path, layer=selected_layer)
    if not gdf.empty and gdf.crs is not None and str(gdf.crs).upper() not in {"EPSG:4326", "OGC:CRS84"}:
        gdf = gdf.to_crs("EPSG:4326")
    return gdf

