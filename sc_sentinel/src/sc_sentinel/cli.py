from __future__ import annotations

import argparse
import json
from pathlib import Path

from .pipeline import prepare_facilities, discover_power, fetch_energy, analyze, run_demo_project
from .analysis.regime_backtest import run_historical_backtest
from .analysis.fusion_engine import compute_multisource_fusion
from .sources.usgs import list_gdb_layers
from .sources.eurostat_comext import fetch_eurostat_eu_imports_from_china
from .sources.gacc_customs import normalize_gacc_customs_csv
from .sources.satellite_stac import run_poc_satellite_extraction
from .sources.portwatch import fetch_all_strategic_ports
from .sources.news_sensor import fetch_and_score_google_news
from .webapp_builder import build_webapp_bundle


def _append_trade_series(target_csv: Path, new_df):
    import pandas as pd
    target_csv.parent.mkdir(parents=True, exist_ok=True)
    if target_csv.exists() and target_csv.stat().st_size > 0:
        existing = pd.read_csv(target_csv)
        if not existing.empty:
            existing["date"] = pd.to_datetime(existing["date"], errors="coerce")
            new_df = pd.concat([existing, new_df], ignore_index=True)
    new_df["date"] = pd.to_datetime(new_df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    if "available_at" in new_df.columns:
        new_df["available_at"] = pd.to_datetime(new_df["available_at"], errors="coerce").dt.strftime("%Y-%m-%d")
    dedup_cols = [c for c in ("date", "region", "metric", "unit", "data_level", "source") if c in new_df.columns]
    new_df = new_df.drop_duplicates(subset=dedup_cols, keep="last").sort_values(["region", "metric", "date"])
    new_df.to_csv(target_csv, index=False, encoding="utf-8")
    return len(new_df)


def main():
    parser = argparse.ArgumentParser(description="Pipeline de recherche énergie–matières critiques (W, Mg) en Chine")
    sub = parser.add_subparsers(dest="command", required=True)

    prep = sub.add_parser("prepare", help="Prépare l'inventaire des sites (Tungstène + Magnésium) et la revue géographique")
    prep.add_argument("--no-magnesium", action="store_true", help="Exclure les 30 sites chinois de magnésium")

    layers = sub.add_parser("list-layers", help="Liste les couches d'une geodatabase USGS")
    layers.add_argument("--gdb", required=True)

    discovery = sub.add_parser("discover", help="Repère les centrales candidates proches des sites")
    discovery.add_argument("--usgs-gdb", default=None)
    discovery.add_argument("--no-usgs", action="store_true", help="Ne pas lire la geodatabase USGS")
    discovery.add_argument("--no-osm", action="store_true", help="Ne pas interroger OpenStreetMap")
    discovery.add_argument("--radius-km", type=float, default=100)

    energy = sub.add_parser("fetch-energy", help="Télécharge Ember et les séries d'émissions Climate TRACE")
    energy.add_argument("--no-ember", action="store_true")
    energy.add_argument("--no-climate-trace", action="store_true")
    energy.add_argument("--max-ct-assets", type=int, default=150)

    eu_cmd = sub.add_parser("fetch-eu-imports", help="Télécharge gratuitement les imports mensuels UE-27 depuis la Chine (Eurostat Comext CN8 : APT, FeW, W, Mg)")
    eu_cmd.add_argument("--start-year", type=int, default=2019)
    eu_cmd.add_argument("--append-to-series", action="store_true", help="Fusionne aussi dans data/raw/tungsten/tungsten_production_monthly.csv")

    gacc_cmd = sub.add_parser("import-gacc", help="Normalise un CSV gratuit des douanes chinoises GACC (stats.customs.gov.cn) par province")
    gacc_cmd.add_argument("--csv", required=True, help="Chemin du CSV téléchargé depuis stats.customs.gov.cn")
    gacc_cmd.add_argument("--flow", choices=["export", "import"], default="export")
    gacc_cmd.add_argument("--append-to-series", action="store_true", help="Fusionne dans data/raw/tungsten/tungsten_production_monthly.csv")

    sub.add_parser("analyze", help="Analyse les retards énergie(t) → matière/flux(t+k) avec contrôle FDR")
    bt_cmd = sub.add_parser("backtest", help="Exécute le backtest causal hors échantillon (Expérimentation 1 : Ember × Eurostat Comext)")
    bt_cmd.add_argument("--threshold-z", type=float, default=1.8, help="Seuil Z-score MAD du GridStress")
    sat_cmd = sub.add_parser("fetch-satellite-poc", help="Extrait gratuitement Landsat Thermique et Sentinel-2 L2A (Planetary Computer STAC) sur les 5 sites POC vérifiés et calcule l'IAMI")
    sat_cmd.add_argument("--start-date", default="2020-01-01")
    sat_cmd.add_argument("--end-date", default="2026-11-30")
    pw_cmd = sub.add_parser("fetch-ports", help="Télécharge gratuitement le trafic journalier IMF PortWatch (7 ports Chine/UE)")
    pw_cmd.add_argument("--start-year", type=int, default=2019)
    news_cmd = sub.add_parser("fetch-news", help="Interroge Google News RSS (2019-2026) et classifie les articles par NLP Supply-Chain")
    news_cmd.add_argument("--start-year", type=int, default=2019)
    news_cmd.add_argument("--end-year", type=int, default=2026)
    sub.add_parser("fuse", help="Exécute le moteur de fusion et corroboration multi-sources SC Sentinel (Énergie + Satellite + Ports + Presse)")
    sub.add_parser("build-webapp", help="Génère les données interactives (webapp/sc_sentinel_data.js) du site web SC Sentinel")
    sub.add_parser("demo", help="Exécute un test de bout en bout avec données entièrement synthétiques")

    all_cmd = sub.add_parser("all", help="Exécute prepare, discover, fetch-energy et analyze")
    all_cmd.add_argument("--usgs-gdb", default=None)
    all_cmd.add_argument("--radius-km", type=float, default=100)
    all_cmd.add_argument("--max-ct-assets", type=int, default=150)
    args = parser.parse_args()
    root = Path.cwd()

    if args.command == "prepare":
        facilities = prepare_facilities(root, include_magnesium=not args.no_magnesium)
        result = {"facilities": len(facilities), "by_mineral": facilities["mineral"].value_counts().to_dict(),
                  "output": "data/processed/china_tungsten_facilities_all.csv"}
    elif args.command == "list-layers":
        result = list_gdb_layers(args.gdb).to_dict("records")
    elif args.command == "discover":
        gdb = "__DISABLED__" if args.no_usgs else args.usgs_gdb
        result = {"nearby_pairs": len(discover_power(root, gdb, not args.no_osm, args.radius_km))}
    elif args.command == "fetch-energy":
        result = fetch_energy(root, not args.no_ember, not args.no_climate_trace, args.max_ct_assets)
    elif args.command == "fetch-eu-imports":
        df_eu = fetch_eurostat_eu_imports_from_china(start_year=args.start_year, raw_dir=root / "data/raw/eurostat")
        out_eu = root / "data/processed/eurostat_eu27_imports_from_china.csv"
        out_eu.parent.mkdir(parents=True, exist_ok=True)
        df_eu.to_csv(out_eu, index=False, encoding="utf-8")
        merged_rows = None
        if args.append_to_series and not df_eu.empty:
            merged_rows = _append_trade_series(root / "data/raw/tungsten/tungsten_production_monthly.csv", df_eu)
        result = {"eurostat_rows": len(df_eu), "output": str(out_eu), "merged_series_rows": merged_rows}
    elif args.command == "import-gacc":
        df_gacc = normalize_gacc_customs_csv(args.csv, flow_direction=args.flow)
        out_gacc = root / f"data/processed/gacc_china_province_{args.flow}s.csv"
        out_gacc.parent.mkdir(parents=True, exist_ok=True)
        df_gacc.to_csv(out_gacc, index=False, encoding="utf-8")
        merged_rows = None
        if args.append_to_series and not df_gacc.empty:
            merged_rows = _append_trade_series(root / "data/raw/tungsten/tungsten_production_monthly.csv", df_gacc)
        result = {"gacc_rows": len(df_gacc), "output": str(out_gacc), "merged_series_rows": merged_rows}
    elif args.command == "analyze":
        result = analyze(root)
    elif args.command == "backtest":
        result = run_historical_backtest(root, threshold_z=args.threshold_z)
    elif args.command == "fetch-satellite-poc":
        result = run_poc_satellite_extraction(root, start_date=args.start_date, end_date=args.end_date)
    elif args.command == "fetch-ports":
        result = fetch_all_strategic_ports(root, start_year=args.start_year)
    elif args.command == "fetch-news":
        result = fetch_and_score_google_news(root, start_year=args.start_year, end_year=args.end_year)
    elif args.command == "fuse":
        result = compute_multisource_fusion(root)
    elif args.command == "build-webapp":
        result = build_webapp_bundle(root)
    elif args.command == "demo":
        result = run_demo_project(root)
    elif args.command == "all":
        prepare_facilities(root)
        try:
            nearby = discover_power(root, args.usgs_gdb, True, args.radius_km)
            discovery_result = {"nearby_pairs": len(nearby)}
        except Exception as exc:
            discovery_result = {"discovery_error": str(exc)}
        energy_result = fetch_energy(root, max_ct_assets=args.max_ct_assets)
        analysis_result = analyze(root)
        result = {"discovery": discovery_result, "energy": energy_result, "analysis": analysis_result}
    else:
        parser.error("Commande inconnue")
        return
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
