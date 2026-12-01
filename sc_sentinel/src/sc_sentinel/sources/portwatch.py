from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd

PORTWATCH_BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
PORTS_DB_QUERY = f"{PORTWATCH_BASE}/PortWatch_ports_database/FeatureServer/0/query"
DAILY_PORTS_QUERY = f"{PORTWATCH_BASE}/Daily_Ports_Data/FeatureServer/0/query"
PORTWATCH_DOC_URL = "https://portwatch.imf.org/"
USER_AGENT = "ENPC-SC-Sentinel/0.3 academic-maritime-research"
# IMF PortWatch est mis à jour chaque mardi (~5-7 jours de latence)
PORTWATCH_PUBLICATION_LAG_DAYS = 7

# Correspondance entre ports stratégiques et filières critiques (amont export Chine + aval import UE)
STRATEGIC_PORTS: dict[str, dict[str, str]] = {
    "Xiamen": {"iso3": "CHN", "role": "china_export", "linked_minerals": "Tungsten,Dysprosium"},
    "Tianjin": {"iso3": "CHN", "role": "china_export", "linked_minerals": "Magnesium,Dysprosium"},
    "Qingdao": {"iso3": "CHN", "role": "china_export", "linked_minerals": "Magnesium,Tungsten"},
    "Guangzhou": {"iso3": "CHN", "role": "china_export", "linked_minerals": "Tungsten,Dysprosium"},
    "Rotterdam": {"iso3": "NLD", "role": "eu_import", "linked_minerals": "Tungsten,Magnesium,Dysprosium"},
    "Antwerp": {"iso3": "BEL", "role": "eu_import", "linked_minerals": "Tungsten,Magnesium,Dysprosium"},
    "Hamburg": {"iso3": "DEU", "role": "eu_import", "linked_minerals": "Tungsten,Magnesium,Dysprosium"},
}


def _arcgis_get(url: str, params: dict, timeout: int = 60) -> dict:
    full_url = f"{url}?{urlencode(params)}"
    req = Request(full_url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def lookup_strategic_ports(cache_dir: Path | None = None) -> pd.DataFrame:
    """Identifie les `portid` officiels IMF PortWatch pour nos 7 ports stratégiques Chine/UE."""
    cache_file = cache_dir / "portwatch_strategic_ports.json" if cache_dir else None
    if cache_file and cache_file.exists():
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
        return pd.DataFrame(rows)

    rows = []
    for target_name, meta in STRATEGIC_PORTS.items():
        where = f"ISO3 = '{meta['iso3']}' AND UPPER(portname) LIKE '%{target_name.upper()}%'"
        payload = _arcgis_get(PORTS_DB_QUERY, {
            "where": where,
            "outFields": "portid,portname,country,ISO3,lat,lon,vessel_count_total,vessel_count_container",
            "returnGeometry": "false",
            "f": "json",
        })
        feats = payload.get("features", [])
        if not feats:
            continue
        # Retient le port principal (plus grand trafic annuel) correspondant au nom recherché
        best = max(
            (f.get("attributes", {}) for f in feats),
            key=lambda a: float(a.get("vessel_count_total") or 0),
        )
        rows.append({
            "target_name": target_name,
            "portid": str(best.get("portid", "")),
            "portname": str(best.get("portname", target_name)),
            "country": str(best.get("country", "")),
            "iso3": str(best.get("ISO3", meta["iso3"])),
            "lat": best.get("lat"),
            "lon": best.get("lon"),
            "role": meta["role"],
            "linked_minerals": meta["linked_minerals"],
            "vessel_count_total": best.get("vessel_count_total"),
        })
        time.sleep(0.1)

    if cache_file:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return pd.DataFrame(rows)


def fetch_daily_port_activity(
    portid: str,
    target_name: str,
    role: str,
    linked_minerals: str,
    start_year: int = 2019,
    cache_dir: Path | None = None,
) -> pd.DataFrame:
    """Télécharge la série journalière IMF PortWatch (2019-2026) par tranches de 3 ans (évite les timeouts `resultOffset`)."""
    cache_file = cache_dir / f"daily_v2_{portid}_{start_year}.json" if cache_dir else None
    if cache_file and cache_file.exists() and cache_file.stat().st_size > 100:
        attrs = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        attrs = []
        slices = [(start_year, 2021), (2022, 2024), (2025, 2027)]
        for y0, y1 in slices:
            if y1 < start_year:
                continue
            where = f"portid = '{portid}' AND year >= {max(y0, start_year)} AND year <= {y1}"
            for attempt in range(3):
                try:
                    payload = _arcgis_get(DAILY_PORTS_QUERY, {
                        "where": where,
                        "outFields": "date,year,month,day,portid,portname,portcalls,portcalls_container,portcalls_dry_bulk,import,export,import_container,export_container,import_dry_bulk,export_dry_bulk",
                        "orderByFields": "date ASC",
                        "resultRecordCount": 2000,
                        "maxRecordCountFactor": 2,
                        "returnGeometry": "false",
                        "f": "json",
                    }, timeout=45)
                    if "error" in payload:
                        time.sleep(1.0 * (attempt + 1))
                        continue
                    feats = payload.get("features", [])
                    attrs.extend(f.get("attributes", {}) for f in feats)
                    break
                except Exception:
                    time.sleep(1.0 * (attempt + 1))
            time.sleep(0.15)
        if cache_file and attrs:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(attrs, ensure_ascii=False), encoding="utf-8")

    if not attrs:
        return pd.DataFrame()
    df = pd.DataFrame(attrs)
    # ArcGIS renvoie `date` en millisecondes epoch UTC ou texte YYYY-MM-DD
    if pd.api.types.is_numeric_dtype(df["date"]):
        df["date"] = pd.to_datetime(df["date"], unit="ms", utc=True).dt.tz_localize(None).dt.normalize()
    else:
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    df = df.dropna(subset=["date"]).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    for col in ("portcalls", "portcalls_container", "portcalls_dry_bulk", "import", "export", "import_container", "export_container", "import_dry_bulk", "export_dry_bulk"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = float("nan")
    df["target_name"] = target_name
    df["role"] = role
    df["linked_minerals"] = linked_minerals
    df["available_at"] = df["date"] + pd.Timedelta(days=PORTWATCH_PUBLICATION_LAG_DAYS)
    # Moyennes mobiles causales sur 28 jours (filtre le bruit week-end/météo sans fuite du futur)
    df["export_total_ma28"] = df["export"].rolling(28, min_periods=14).mean()
    df["import_total_ma28"] = df["import"].rolling(28, min_periods=14).mean()
    df["portcalls_ma28"] = df["portcalls"].rolling(28, min_periods=14).mean()
    df["source"] = "IMF PortWatch (AIS-derived port activity)"
    df["source_url"] = PORTWATCH_DOC_URL
    df["caveat"] = "Flux portuaire agrégé tous cargos (ne distingue pas le contenu métallique d'un conteneur)."
    return df


def fetch_all_strategic_ports(root: str | Path = ".", start_year: int = 2019) -> dict:
    """Télécharge les 7 ports stratégiques Chine/UE et exporte les tables journalière et mensuelle."""
    root = Path(root)
    cache_dir = root / "data/raw/portwatch"
    ports_meta = lookup_strategic_ports(cache_dir=cache_dir)
    if ports_meta.empty:
        raise RuntimeError("Impossible de récupérer la liste des ports stratégiques IMF PortWatch.")
    meta_out = root / "data/processed/portwatch_strategic_ports_meta.csv"
    meta_out.parent.mkdir(parents=True, exist_ok=True)
    ports_meta.to_csv(meta_out, index=False, encoding="utf-8-sig")

    daily_chunks = []
    for row in ports_meta.itertuples(index=False):
        df_p = fetch_daily_port_activity(
            portid=row.portid,
            target_name=row.target_name,
            role=row.role,
            linked_minerals=row.linked_minerals,
            start_year=start_year,
            cache_dir=cache_dir,
        )
        if not df_p.empty:
            daily_chunks.append(df_p)

    daily_all = pd.concat(daily_chunks, ignore_index=True) if daily_chunks else pd.DataFrame()
    daily_out = root / "data/processed/portwatch_daily_activity_REAL.csv"
    daily_all.to_csv(daily_out, index=False, encoding="utf-8-sig")

    if daily_all.empty:
        return {"status": "empty", "ports_found": len(ports_meta)}

    daily_all["month_date"] = daily_all["date"].dt.to_period("M").dt.to_timestamp()
    monthly = daily_all.groupby(["target_name", "portid", "role", "linked_minerals", "month_date"], as_index=False).agg(
        days_observed=("date", "count"),
        portcalls_sum=("portcalls", "sum"),
        portcalls_container_sum=("portcalls_container", "sum"),
        export_mt_sum=("export", "sum"),
        import_mt_sum=("import", "sum"),
        export_container_mt_sum=("export_container", "sum"),
        import_container_mt_sum=("import_container", "sum"),
        last_obs_date=("date", "max"),
    ).rename(columns={"month_date": "date"})
    monthly["available_at"] = monthly["last_obs_date"] + pd.Timedelta(days=PORTWATCH_PUBLICATION_LAG_DAYS)
    monthly_out = root / "data/processed/portwatch_monthly_activity_REAL.csv"
    monthly.to_csv(monthly_out, index=False, encoding="utf-8-sig")

    return {
        "status": "ok_real_portwatch",
        "ports_fetched": sorted(daily_all["target_name"].unique().tolist()),
        "daily_rows": len(daily_all),
        "monthly_rows": len(monthly),
        "date_range": [str(daily_all["date"].min().date()), str(daily_all["date"].max().date())],
        "daily_csv": str(daily_out),
        "monthly_csv": str(monthly_out),
    }
