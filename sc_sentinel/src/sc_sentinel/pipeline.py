from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

from .config import load_config, project_path
from .facilities import load_facilities
from .geo import add_nearest_power_candidates, write_points_geojson, write_proximity_geojson
from .logging_utils import get_logger
from .sources.osm import fetch_osm_power_assets
from .sources.usgs import load_usgs_power_layer
from .sources.ember import download_china_monthly, make_province_totals, make_province_fuel_series
from .sources.climate_trace import (
    ClimateTraceClient, filter_near_facilities, list_to_json, fetch_nearby_asset_timeseries,
)
from .sources.tungsten import load_tungsten_production
from .analysis.correlation import monthly_nearby_power_proxy, province_energy_for_join, national_energy_for_join, lagged_correlations
from .demo import run_demo


def _mkdirs(root: Path):
    for relative in [
        "data/raw/usgs", "data/raw/osm", "data/raw/ember", "data/raw/climate_trace",
        "data/raw/tungsten", "data/processed", "reports", "logs",
    ]:
        (root / relative).mkdir(parents=True, exist_ok=True)


def prepare_facilities(
    root: str | Path = ".",
    include_magnesium: bool = True,
    include_dysprosium: bool = True,
) -> pd.DataFrame:
    root = Path(root)
    cfg = load_config(root / "config/settings.yaml")
    _mkdirs(root)
    extra_csvs = []
    if include_magnesium and cfg["paths"].get("user_magnesium_facilities"):
        mg_path = project_path(cfg, cfg["paths"]["user_magnesium_facilities"])
        if mg_path.exists():
            extra_csvs.append(mg_path)
    if include_dysprosium and cfg["paths"].get("user_dysprosium_facilities"):
        dy_path = project_path(cfg, cfg["paths"]["user_dysprosium_facilities"])
        if dy_path.exists():
            extra_csvs.append(dy_path)
    if cfg["paths"].get("poc_cv_sites"):
        cv_path = project_path(cfg, cfg["paths"]["poc_cv_sites"])
        if cv_path.exists():
            extra_csvs.append(cv_path)
    facilities = load_facilities(
        project_path(cfg, cfg["paths"]["user_facilities"]),
        project_path(cfg, cfg["paths"]["usgs_pilot_mines"]),
        extra_csvs=extra_csvs,
    )
    output = root / "data/processed/china_tungsten_facilities_all.csv"
    facilities.to_csv(output, index=False, encoding="utf-8-sig")
    write_points_geojson(
        facilities, str(root / "data/processed/china_tungsten_facilities_all.geojson"),
        id_col="facility_id", name_col="facility_name",
        properties=["mineral", "province", "grid_operator", "facility_stage", "status", "coordinate_quality", "facility_origin"],
    )
    qa = facilities[["facility_id", "mineral", "facility_name", "province", "grid_operator", "facility_stage", "status",
                     "latitude", "longitude", "coordinate_precision", "coordinate_quality",
                     "shared_centroid_count", "centroid_collision_warning", "facility_origin"]].copy()
    qa["manual_site_footprint_required"] = qa.coordinate_quality.isin(["approximate", "to_verify"])
    qa.to_csv(root / "data/processed/facility_geolocation_review.csv", index=False, encoding="utf-8-sig")
    get_logger().info("%s sites exportés (%s inventaire W + %s autres/mines)",
                      len(facilities), (facilities.facility_origin == "user_inventory").sum(),
                      (facilities.facility_origin != "user_inventory").sum())
    return facilities


def discover_power(root: str | Path = ".", usgs_gdb: str | None = None,
                   use_osm: bool = True, radius_km: float = 100) -> pd.DataFrame:
    root = Path(root)
    cfg = load_config(root / "config/settings.yaml")
    facilities = prepare_facilities(root)
    sources = []
    logger = get_logger()

    gdb = None if usgs_gdb == "__DISABLED__" else (Path(usgs_gdb) if usgs_gdb else project_path(cfg, cfg["paths"]["usgs_gdb"]))
    if gdb is not None and gdb.exists():
        try:
            usgs = load_usgs_power_layer(gdb, layer=cfg["paths"].get("usgs_power_layer"))
            if not usgs.empty:
                sources.append(usgs)
                logger.info("%s centrales candidates importées depuis USGS", len(usgs))
        except Exception as exc:
            logger.exception("Lecture de la couche USGS impossible : %s", exc)
    else:
        logger.info("Geodatabase USGS non fournie / désactivée : %s", gdb)

    if use_osm:
        try:
            osm, payload = fetch_osm_power_assets(
                facilities, radius_km=radius_km,
                overpass_url=cfg["sources"]["overpass_url"],
            )
            raw_path = root / cfg["paths"]["raw_osm"]
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            if not osm.empty:
                sources.append(osm)
                logger.info("%s centrales/générateurs candidats OSM trouvés", len(osm))
        except Exception as exc:
            logger.exception("Recherche Overpass/OSM échouée : %s", exc)

    if not sources:
        raise RuntimeError(
            "Aucune centrale trouvée. Télécharger le GDB USGS dans data/raw/usgs ou relancer discover avec Internet pour OSM."
        )
    power = pd.concat(sources, ignore_index=True, sort=False)
    power = power.drop_duplicates(subset=["power_asset_id"]).reset_index(drop=True)
    power.to_csv(root / "data/processed/power_assets_discovered.csv", index=False, encoding="utf-8-sig")
    write_points_geojson(
        power, str(root / "data/processed/power_assets_discovered.geojson"),
        id_col="power_asset_id", name_col="power_asset_name",
        properties=["fuel_type", "capacity_mw", "operator", "source", "coordinate_precision"],
    )
    nearby = add_nearest_power_candidates(facilities, power, max_radius_km=radius_km)
    nearby.to_csv(root / "data/processed/nearby_power_candidates.csv", index=False, encoding="utf-8-sig")
    write_proximity_geojson(nearby, str(root / "data/processed/site_power_candidate_links.geojson"))
    logger.info("%s centrales candidates; %s paires site–centrale dans un rayon de %.0f km",
                len(power), len(nearby), radius_km)
    return nearby


def fetch_energy(root: str | Path = ".", fetch_ember: bool = True,
                 fetch_climate_trace: bool = True, max_ct_assets: int = 150) -> dict:
    root = Path(root)
    cfg = load_config(root / "config/settings.yaml")
    _mkdirs(root)
    outputs: dict[str, object] = {}
    logger = get_logger()
    facilities_path = root / "data/processed/china_tungsten_facilities_all.csv"
    if not facilities_path.exists():
        prepare_facilities(root)

    if fetch_ember:
        try:
            ember = download_china_monthly(
                cfg["sources"]["ember_china_monthly_url"], root / cfg["paths"]["raw_ember"]
            )
            ember.to_csv(root / "data/processed/ember_province_generation_by_source.csv", index=False)
            totals = make_province_totals(ember)
            totals.to_csv(root / "data/processed/ember_province_total_generation.csv", index=False)
            outputs["ember_rows"] = len(ember)
            outputs["ember_provinces"] = int(totals.province.nunique()) if not totals.empty else 0
            logger.info("Ember : %s lignes, %s provinces", len(ember), outputs["ember_provinces"])
        except Exception as exc:
            outputs["ember_error"] = str(exc)
            logger.exception("Téléchargement/normalisation Ember impossible : %s", exc)

    if fetch_climate_trace:
        try:
            client = ClimateTraceClient(
                base_url=cfg["sources"]["climate_trace_base_url"],
                gas=cfg["sources"]["climate_trace_gas"],
            )
            assets = client.get_china_power_assets(
                year=int(cfg["sources"].get("climate_trace_assets_year", 2026)),
                page_size=int(cfg["sources"].get("climate_trace_page_size", 100)),
            )
            list_to_json(assets, root / cfg["paths"]["raw_climate_trace_assets"])
            facilities = pd.read_csv(facilities_path)
            nearby = filter_near_facilities(assets, facilities, radius_km=float(cfg["spatial"].get("climate_trace_radius_km", 150)))
            nearby.to_csv(root / "data/processed/climate_trace_nearby_power_assets.csv", index=False)
            monthly = fetch_nearby_asset_timeseries(
                client, nearby,
                start=cfg["sources"]["climate_trace_start"], end=cfg["sources"]["climate_trace_end"],
                max_assets=max_ct_assets, raw_dir=root / "data/raw/climate_trace",
            )
            processed_ct_monthly = root / cfg["paths"].get(
                "processed_climate_trace_monthly", "data/processed/climate_trace_nearby_emissions_monthly.csv"
            )
            processed_ct_monthly.parent.mkdir(parents=True, exist_ok=True)
            monthly.to_csv(processed_ct_monthly, index=False)
            proxy = monthly_nearby_power_proxy(monthly, nearby, balanced_panel_only=True)
            proxy.to_csv(root / "data/processed/nearby_power_emissions_monthly.csv", index=False)
            outputs.update({
                "climate_trace_power_assets": len(assets),
                "climate_trace_nearby_pairs": len(nearby),
                "climate_trace_monthly_emissions_rows": len(monthly),
                "climate_trace_note": "Monthly asset emissions estimate; not monthly MWh generation or plant-to-mine delivered electricity.",
            })
            logger.info("Climate TRACE : %s actifs totaux, %s relations de proximité, %s observations mensuelles d'émissions",
                        len(assets), len(nearby), len(monthly))
        except Exception as exc:
            outputs["climate_trace_error"] = str(exc)
            logger.exception("Collecte Climate TRACE impossible : %s", exc)
    return outputs


def _write_analysis_summary(result: pd.DataFrame, path: Path):
    lines = [
        "# Résumé de l'analyse énergie – tungstène",
        "",
        "**Important :** ces tests mesurent des associations temporelles exploratoires, pas une causalité ni une relation contractuelle d'alimentation électrique.",
        "Les données Ember sont provinciales. Les données Climate TRACE sont des émissions estimées de centrales proches, pas des MWh livrés au site.",
        "",
    ]
    if result.empty:
        lines.append("Aucun résultat calculable : vérifier la disponibilité et l'alignement des séries.")
    else:
        valid = result[result.status.eq("exploratory_association_not_causality")].copy()
        if valid.empty:
            lines.append("Aucune paire ne dispose de suffisamment d'observations variables pour un calcul de corrélation fiable.")
        else:
            valid["abs_spearman"] = valid.spearman_r.abs()
            valid = valid.sort_values(["abs_spearman", "n"], ascending=[False, False]).head(10)
            lines += ["## Dix associations avec la plus grande corrélation de rang absolue", "",
                      "Ce classement est exploratoire et ne constitue pas une preuve de causalité.", "",
                      "| Région | Produit / Flux | Niveau | Énergie | Transformation | Avance énergie (mois) | n | Spearman | p-value | q-FDR (BH) |",
                      "|---|---|---|---|---|---:|---:|---:|---:|---:|"]
            for row in valid.itertuples(index=False):
                q_val = getattr(row, "spearman_q_fdr_bh", float("nan"))
                q_txt = f"{q_val:.4f}" if pd.notna(q_val) else "n/a"
                lines.append(
                    f"| {row.region} | {row.tungsten_metric} | {row.data_level} | {row.energy_metric} | {row.transform} | "
                    f"{row.energy_lead_months} | {row.n} | {row.spearman_r:.3f} | {row.spearman_p:.4f} | {q_txt} |"
                )
    lines += ["", "## Lecture", "",
              "- `energy_lead_months = k` compare l'énergie du mois t au tungstène du mois t+k.",
              "- Les niveaux peuvent être corrélés à cause de tendances communes ; examiner en priorité les variations mensuelles et les variations sur 12 mois.",
              "- Vérifier les ruptures par des événements indépendants : restrictions électriques, quotas, maintenance, incidents, stocks et commerce.",
              "- Pour parler d'une mine, la série tungstène doit être `data_level=mine` et `region=facility_id`. Pour Ember, utiliser `data_level=province` et un nom de province concordant."]
    path.write_text("\n".join(lines), encoding="utf-8")


def analyze(root: str | Path = ".") -> dict:
    root = Path(root)
    cfg = load_config(root / "config/settings.yaml")
    _mkdirs(root)
    production_path = root / cfg["paths"]["tungsten_production"]
    if not production_path.exists() or production_path.stat().st_size == 0:
        return {"status": "awaiting_tungsten_series", "message": "Ajouter une série mensuelle dans data/raw/tungsten/tungsten_production_monthly.csv."}
    tungsten = load_tungsten_production(production_path)
    if tungsten.empty:
        return {"status": "awaiting_tungsten_series", "message": "Le fichier tungstène contient seulement son en-tête : aucune observation à analyser."}

    results = []
    minimum = int(cfg["analysis"]["minimum_months_for_correlation"])
    lags = tuple(int(x) for x in cfg["analysis"]["lags_months"])

    # Province & National (incluant trade_proxy provincial type GACC et national/UE type Eurostat Comext).
    ember_path = root / "data/processed/ember_province_total_generation.csv"
    ember_by_source_path = root / "data/processed/ember_province_generation_by_source.csv"
    if ember_path.exists():
        ember = pd.read_csv(ember_path, parse_dates=["date"])
        energy_chunks = [province_energy_for_join(ember)]
        if ember_by_source_path.exists():
            ember_sources = pd.read_csv(ember_by_source_path, parse_dates=["date"])
            fuel_series = make_province_fuel_series(ember_sources, fuels=("hydro", "coal"))
            if not fuel_series.empty:
                energy_chunks.append(fuel_series)
        prov_energy = pd.concat(energy_chunks, ignore_index=True)

        national_aliases = {"china", "chn", "china pr", "prc", "eu27", "eu27_2020", "eu27_from_china"}
        lvl = tungsten.data_level.str.lower().str.strip()
        reg_lower = tungsten.region.astype(str).str.strip().str.lower()

        # Séries provinciales (production provinciale ou exportations provinciales GACC trade_proxy)
        tungsten_province = tungsten[lvl.eq("province") | (lvl.eq("trade_proxy") & ~reg_lower.isin(national_aliases))]
        if not tungsten_province.empty:
            result = lagged_correlations(prov_energy, tungsten_province, min_observations=minimum, lags=lags)
            if not result.empty:
                results.append(result)

        # Séries nationales / bilatérales Chine -> UE27 (production nationale ou trade_proxy Comtrade / Eurostat Comext)
        tungsten_national = tungsten[lvl.eq("national") | (lvl.eq("trade_proxy") & reg_lower.isin(national_aliases))].copy()
        if not tungsten_national.empty:
            national_energy = national_energy_for_join(ember)
            tungsten_national["region"] = "China"
            result = lagged_correlations(national_energy, tungsten_national, min_observations=minimum, lags=lags)
            if not result.empty:
                results.append(result)

    # Site : émissions mensuelles estimées des centrales proches vs production de la mine/usine.
    nearby_path = root / "data/processed/nearby_power_emissions_monthly.csv"
    tungsten_site = tungsten[tungsten.data_level.str.lower().isin(["mine", "facility"])]
    if nearby_path.exists() and not tungsten_site.empty:
        power_proxy = pd.read_csv(nearby_path, parse_dates=["date"])
        result = lagged_correlations(power_proxy, tungsten_site, min_observations=minimum, lags=lags)
        if not result.empty:
            results.append(result)

    if not results:
        summary_path = root / "reports/analysis_summary.md"
        _write_analysis_summary(pd.DataFrame(), summary_path)
        return {"status": "no_comparable_series", "message":
                "Aucune paire de séries de même niveau géographique n'a été trouvée. Vérifier les régions, facility_id et data_level.",
                "summary": str(summary_path)}

    output = pd.concat(results, ignore_index=True)
    out_path = root / "reports/energy_tungsten_correlations.csv"
    output.to_csv(out_path, index=False, encoding="utf-8-sig")
    summary_path = root / "reports/analysis_summary.md"
    _write_analysis_summary(output, summary_path)
    return {"status": "ok", "rows": len(output), "output": str(out_path), "summary": str(summary_path)}


def run_demo_project(root: str | Path = "."):
    root = Path(root)
    results = run_demo(root)
    return {
        "status": "demo_synthetic",
        "rows": len(results),
        "correlations": str(root / "reports/demo_correlations_SYNTHETIC.csv"),
        "chart": str(root / "reports/demo_energy_tungsten_SYNTHETIC.png"),
        "warning": "Toutes les valeurs sont fictives : ne pas citer comme résultat empirique.",
    }
