from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd

PC_STAC_SEARCH_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_DATA_STATS_URL = "https://planetarycomputer.microsoft.com/api/data/v1/item/statistics"
PC_DATA_CROP_URL = "https://planetarycomputer.microsoft.com/api/data/v1/item/crop"
USER_AGENT = "ENPC-SC-Sentinel/0.3 academic-remote-sensing-research"


def _bbox_from_geometry(geom: dict) -> list[float]:
    coords = []
    gtype = geom.get("type")
    if gtype == "Polygon":
        for ring in geom["coordinates"]:
            coords.extend(ring)
    elif gtype == "MultiPolygon":
        for poly in geom["coordinates"]:
            for ring in poly:
                coords.extend(ring)
    lons = [pt[0] for pt in coords]
    lats = [pt[1] for pt in coords]
    return [min(lons), min(lats), max(lons), max(lats)]


def build_rural_background_box(geom: dict, shift_lon_deg: float = 0.035, shift_lat_deg: float = 0.025, half_size_deg: float = 0.012) -> dict:
    """Crée un polygone témoin rural décalé (~3-4 km) pour annuler la saison et la météo sur Landsat LST."""
    minx, miny, maxx, maxy = _bbox_from_geometry(geom)
    cx = 0.5 * (minx + maxx) + shift_lon_deg
    cy = 0.5 * (miny + maxy) + shift_lat_deg
    return {
        "type": "Polygon",
        "coordinates": [[
            [round(cx - half_size_deg, 6), round(cy - half_size_deg, 6)],
            [round(cx + half_size_deg, 6), round(cy - half_size_deg, 6)],
            [round(cx + half_size_deg, 6), round(cy + half_size_deg, 6)],
            [round(cx - half_size_deg, 6), round(cy + half_size_deg, 6)],
            [round(cx - half_size_deg, 6), round(cy - half_size_deg, 6)],
        ]],
    }


def _http_json(url: str, body: dict | None = None, timeout: int = 45, cache_file: Path | None = None) -> dict:
    if cache_file is not None and cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))
    data_bytes = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data_bytes is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data_bytes, headers=headers, method="POST" if data_bytes is not None else "GET")
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(raw)
    return json.loads(raw.decode("utf-8"))


def search_stac_items(
    collection: str,
    geometry: dict,
    start_date: str,
    end_date: str,
    max_cloud_pct: float | None = 25.0,
    limit: int = 100,
    cache_dir: Path | None = None,
) -> list[dict]:
    """Interroge gratuitement le catalogue STAC Microsoft Planetary Computer (sans clé API)."""
    bbox = _bbox_from_geometry(geometry)
    payload: dict = {
        "collections": [collection],
        "bbox": bbox,
        "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
        "limit": int(limit),
    }
    if max_cloud_pct is not None and collection in {"sentinel-2-l2a", "landsat-c2-l2"}:
        payload["query"] = {"eo:cloud_cover": {"lt": float(max_cloud_pct)}}
    cache_file = None
    if cache_dir is not None:
        h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:12]
        cache_file = cache_dir / f"search_{collection}_{h}.json"
    res = _http_json(PC_STAC_SEARCH_URL, body=payload, timeout=45, cache_file=cache_file)
    return res.get("features", [])


def fetch_polygon_stats(
    collection: str,
    item_id: str,
    geometry: dict,
    assets: list[str],
    cache_dir: Path | None = None,
) -> dict:
    """Calcule côté serveur TiTiler les statistiques exactes des pixels à l'intérieur du polygone GeoJSON."""
    query_pairs = [("collection", collection), ("item", item_id)] + [("assets", a) for a in assets]
    url = f"{PC_DATA_STATS_URL}?{urlencode(query_pairs)}"
    feature = {"type": "Feature", "geometry": geometry, "properties": {}}
    cache_file = None
    if cache_dir is not None:
        key = f"{collection}|{item_id}|{'_'.join(assets)}|{json.dumps(geometry, sort_keys=True)}"
        h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
        cache_file = cache_dir / f"stats_{collection}_{h}.json"
    return _http_json(url, body=feature, timeout=45, cache_file=cache_file)


def _select_monthly_best_items(items: list[dict], max_per_month: int = 1) -> list[dict]:
    """Retient les meilleures scènes (couverture nuageuse minimale) par mois calendaire."""
    by_month: dict[str, list[dict]] = {}
    for it in items:
        dt_str = (it.get("properties") or {}).get("datetime") or ""
        if len(dt_str) < 7:
            continue
        ym = dt_str[:7]
        by_month.setdefault(ym, []).append(it)
    selected = []
    for ym in sorted(by_month.keys()):
        ranked = sorted(
            by_month[ym],
            key=lambda x: float((x.get("properties") or {}).get("eo:cloud_cover", 0.0)),
        )
        selected.extend(ranked[:max_per_month])
    return selected


def _extract_stat_block(stats_payload: dict, asset_name: str) -> dict:
    props = stats_payload.get("properties") or {}
    stats = props.get("statistics") or stats_payload
    for key, val in stats.items():
        if key == asset_name or key.startswith(f"{asset_name}_"):
            if isinstance(val, dict):
                return val
    return {}


def extract_landsat_thermal_series(
    site_id: str,
    label: str,
    geometry: dict,
    start_date: str = "2020-01-01",
    end_date: str = "2026-11-30",
    max_cloud_pct: float = 25.0,
    max_per_month: int = 2,
    cache_dir: Path | None = None,
    pause_s: float = 0.15,
    bg_shift: tuple[float, float] = (0.035, 0.025),
) -> pd.DataFrame:
    """Extrait la température de surface thermique Landsat 8/9 (`lwir11` -> °C) sur le site ET sur un témoin rural à 3 km.

    Découpe la recherche par tranches de 2 ans pour ne jamais être tronqué par la limite STAC de 250 scènes.
    """
    y0, y1 = int(start_date[:4]), int(end_date[:4])
    items: list[dict] = []
    seen_ids: set[str] = set()
    for yr in range(y0, y1 + 1, 2):
        w_start = max(start_date, f"{yr}-01-01")
        w_end = min(end_date, f"{min(yr + 1, y1)}-12-31")
        for it in search_stac_items("landsat-c2-l2", geometry, w_start, w_end, max_cloud_pct=max_cloud_pct, limit=250, cache_dir=cache_dir):
            if it["id"] not in seen_ids:
                seen_ids.add(it["id"])
                items.append(it)
    l89 = [it for it in items if str((it.get("properties") or {}).get("platform", "")).lower() in {"landsat-8", "landsat-9"}]
    chosen = _select_monthly_best_items(l89, max_per_month=max_per_month)
    bg_poly = build_rural_background_box(geometry, shift_lon_deg=bg_shift[0], shift_lat_deg=bg_shift[1])

    def _process_one(it: dict) -> dict | None:
        item_id = it["id"]
        props = it.get("properties") or {}
        dt = pd.to_datetime(props.get("datetime"), errors="coerce")
        if pd.isna(dt):
            return None
        try:
            st_site = fetch_polygon_stats("landsat-c2-l2", item_id, geometry, ["lwir11"], cache_dir=cache_dir)
            st_bg = fetch_polygon_stats("landsat-c2-l2", item_id, bg_poly, ["lwir11"], cache_dir=cache_dir)
        except Exception:
            return None
        b_site = _extract_stat_block(st_site, "lwir11")
        b_bg = _extract_stat_block(st_bg, "lwir11")
        if not b_site or not b_bg or b_site.get("valid_percent", 0) < 30 or b_bg.get("valid_percent", 0) < 30:
            return None
        dn_to_c = lambda dn: float(dn) * 0.00341802 + 149.0 - 273.15
        t_site_mean = dn_to_c(b_site["mean"])
        t_site_p98 = dn_to_c(b_site.get("percentile_98", b_site["max"]))
        t_bg_med = dn_to_c(b_bg.get("median", b_bg["mean"]))
        return {
            "site_id": site_id,
            "zone_label": label,
            "sensor": "Landsat-8/9 C2 L2 (lwir11)",
            "item_id": item_id,
            "observation_date": dt.tz_localize(None) if dt.tzinfo else dt,
            "available_at": (dt.tz_localize(None) if dt.tzinfo else dt) + pd.Timedelta(days=3),
            "scene_cloud_pct": float(props.get("eo:cloud_cover", 0.0)),
            "valid_pixel_pct": float(b_site.get("valid_percent", 0.0)),
            "site_lst_mean_c": round(t_site_mean, 2),
            "site_lst_p98_c": round(t_site_p98, 2),
            "rural_bg_lst_med_c": round(t_bg_med, 2),
            "delta_lst_mean_c": round(t_site_mean - t_bg_med, 2),
            "delta_lst_hotspot_c": round(t_site_p98 - t_bg_med, 2),
            "coordinate_quality": "verified_polygon",
            "source_url": f"https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2/items/{item_id}",
        }

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for r in pool.map(_process_one, chosen) if r is not None]
    return pd.DataFrame(rows).sort_values("observation_date").reset_index(drop=True) if rows else pd.DataFrame()


def extract_sentinel2_optical_series(
    site_id: str,
    label: str,
    geometry: dict,
    start_date: str = "2020-01-01",
    end_date: str = "2026-11-30",
    max_cloud_pct: float = 20.0,
    max_per_month: int = 1,
    cache_dir: Path | None = None,
    pause_s: float = 0.15,
) -> pd.DataFrame:
    """Extrait les réflectances Sentinel-2 L2A (B02, B03, B04, B08, B11, B12, SCL) sur le polygone exact.

    Calcule les indices biophysiques interprétables :
    - NDVI (végétation / revégétalisation d'une mine fermée comme Kuimeishan)
    - BSI (Bare Soil Index : surface minérale excavée à nu)
    - MNDWI (eau libre / pulpe fraîche dans les bassins de résidus)
    - SWIR_ratio (B12/B11 : anomalie radiative haute température / minerai nu)
    """
    items = search_stac_items("sentinel-2-l2a", geometry, start_date, end_date, max_cloud_pct=max_cloud_pct, limit=300, cache_dir=cache_dir)
    chosen = _select_monthly_best_items(items, max_per_month=max_per_month)

    def _process_s2(it: dict) -> dict | None:
        item_id = it["id"]
        props = it.get("properties") or {}
        dt = pd.to_datetime(props.get("datetime"), errors="coerce")
        if pd.isna(dt):
            return None
        try:
            st = fetch_polygon_stats("sentinel-2-l2a", item_id, geometry, ["B02", "B03", "B04", "B08", "B11", "B12"], cache_dir=cache_dir)
        except Exception:
            return None
        vals = {}
        valid_pct = 100.0
        for b in ("B02", "B03", "B04", "B08", "B11", "B12"):
            blk = _extract_stat_block(st, b)
            if not blk or blk.get("mean") is None:
                return None
            mean_dn = float(blk["mean"])
            try:
                pb = float(props.get("s2:processing_baseline", 0.0) or 0.0)
            except (TypeError, ValueError):
                pb = 0.0
            if pb >= 4.0 or (pb == 0.0 and (dt.year > 2022 or (dt.year == 2022 and dt.month >= 2))):
                mean_dn = max(1.0, mean_dn - 1000.0)
            vals[b] = mean_dn / 10000.0
            valid_pct = min(valid_pct, float(blk.get("valid_percent", 0.0)))
        if valid_pct < 30.0:
            return None
        b2, b3, b4, b8, b11, b12 = vals["B02"], vals["B03"], vals["B04"], vals["B08"], vals["B11"], vals["B12"]
        ndvi = (b8 - b4) / max(1e-6, b8 + b4)
        mndwi = (b3 - b11) / max(1e-6, b3 + b11)
        bsi = ((b11 + b4) - (b8 + b2)) / max(1e-6, (b11 + b4) + (b8 + b2))
        swir_ratio = b12 / max(1e-6, b11)
        return {
            "site_id": site_id,
            "zone_label": label,
            "sensor": "Sentinel-2 L2A (10m/20m)",
            "item_id": item_id,
            "observation_date": dt.tz_localize(None) if dt.tzinfo else dt,
            "available_at": (dt.tz_localize(None) if dt.tzinfo else dt) + pd.Timedelta(days=1),
            "scene_cloud_pct": float(props.get("eo:cloud_cover", 0.0)),
            "valid_pixel_pct": round(valid_pct, 1),
            "ndvi_mean": round(ndvi, 4),
            "bsi_bare_mineral": round(bsi, 4),
            "mndwi_water_slurry": round(mndwi, 4),
            "swir_b12_b11_ratio": round(swir_ratio, 4),
            "coordinate_quality": "verified_polygon",
            "source_url": f"https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/{item_id}",
        }

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for r in pool.map(_process_s2, chosen) if r is not None]
    return pd.DataFrame(rows).sort_values("observation_date").reset_index(drop=True) if rows else pd.DataFrame()


def run_poc_satellite_extraction(
    root: str | Path = ".",
    start_date: str = "2020-01-01",
    end_date: str = "2026-11-30",
) -> dict:
    """Extrait les séries réelles Landsat Thermique & Sentinel-2 L2A sur les polygones vérifiés du POC et calcule l'IAMI."""
    from ..analysis.iami import compute_iami_series

    root = Path(root)
    geojson_path = root / "data/processed/poc_cv_footprints_verified.geojson"
    if not geojson_path.exists():
        raise FileNotFoundError(f"Polygones vérifiés introuvables : {geojson_path}")
    fc = json.loads(geojson_path.read_text(encoding="utf-8"))
    by_osm_id = {f["properties"]["osm_id"]: f for f in fc.get("features", [])}
    cache_dir = root / "data/raw/satellite/stac_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extraction Thermique Landsat 8/9 (Fugu Magnésium vs témoin négatif Xiamen Haicang APT — buffer à l'ouest dans les terres !)
    thermal_targets = [
        ("POC-CV-04", "way/1451100312", "Fugu Complexe Carbo-Magnésium (Shaanxi)", (0.035, 0.025)),
        ("POC-CV-05", "way/654501863", "Xiamen Haicang Halls APT Fermés (Témoin négatif)", (-0.045, 0.015)),
    ]
    thermal_dfs = []
    for site_id, osm_id, label, bg_shift in thermal_targets:
        feat = by_osm_id.get(osm_id)
        if not feat:
            continue
        df_t = extract_landsat_thermal_series(
            site_id=site_id, label=label, geometry=feat["geometry"],
            start_date=start_date, end_date=end_date, max_cloud_pct=25.0, max_per_month=1,
            cache_dir=cache_dir, pause_s=0.1, bg_shift=bg_shift,
        )
        if not df_t.empty:
            df_t = compute_iami_series(df_t, signal_col="delta_lst_hotspot_c", higher_is_more_active=True, min_history=6)
            thermal_dfs.append(df_t)

    thermal_all = pd.concat(thermal_dfs, ignore_index=True) if thermal_dfs else pd.DataFrame()
    thermal_out = root / "data/processed/poc_cv_landsat_thermal_iami_REAL.csv"
    thermal_all.to_csv(thermal_out, index=False, encoding="utf-8-sig")

    # 2. Extraction Optique Sentinel-2 L2A (Mines actives vs Mine fermée Kuimeishan)
    optical_targets = [
        ("POC-CV-01", "way/225077226", "Sandaozhuang — Fosse W/Mo active (Henan)", "bsi_bare_mineral"),
        ("POC-CV-02", "way/103816909", "Bayan Obo — Main Pit REE actif (Mongolie-Int.)", "bsi_bare_mineral"),
        ("POC-CV-02-TAIL", "way/546692950", "Bayan Obo — Bassin de résidus ouest", "mndwi_water_slurry"),
        ("POC-CV-03", "relation/22123775", "Nui Phao — Complexe W actif sous mousson (Vietnam)", "bsi_bare_mineral"),
        ("POC-CV-03-ALT", "way/531687652", "Kuimeishan — Ancienne mine fermée/revégétalisée 2018", "bsi_bare_mineral"),
    ]
    optical_dfs = []
    for site_id, osm_id, label, sig_col in optical_targets:
        feat = by_osm_id.get(osm_id)
        if not feat:
            continue
        cloud_cap = 35.0 if site_id in {"POC-CV-03", "POC-CV-03-ALT"} else 20.0
        df_o = extract_sentinel2_optical_series(
            site_id=site_id, label=label, geometry=feat["geometry"],
            start_date=start_date, end_date=end_date, max_cloud_pct=cloud_cap, max_per_month=1,
            cache_dir=cache_dir, pause_s=0.1,
        )
        if not df_o.empty:
            df_o = compute_iami_series(df_o, signal_col=sig_col, higher_is_more_active=True, min_history=6)
            optical_dfs.append(df_o)

    optical_all = pd.concat(optical_dfs, ignore_index=True) if optical_dfs else pd.DataFrame()
    optical_out = root / "data/processed/poc_cv_sentinel2_optical_iami_REAL.csv"
    optical_all.to_csv(optical_out, index=False, encoding="utf-8-sig")

    return {
        "status": "ok_real_satellite_data",
        "landsat_thermal_rows": len(thermal_all),
        "sentinel2_optical_rows": len(optical_all),
        "landsat_csv": str(thermal_out),
        "sentinel2_csv": str(optical_out),
    }

