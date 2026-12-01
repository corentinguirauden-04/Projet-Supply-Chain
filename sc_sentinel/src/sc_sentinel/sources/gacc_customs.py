from __future__ import annotations

from pathlib import Path
import re
import pandas as pd

GACC_PORTAL_URL = "https://stats.customs.gov.cn/"
GACC_PUBLICATION_LAG_DAYS = 22

# Traduction des provinces chinoises issues du portail officiel GACC (收发货人注册地)
GACC_PROVINCE_MAP: dict[str, str] = {
    "北京市": "Beijing", "天津市": "Tianjin", "河北省": "Hebei", "山西省": "Shanxi",
    "内蒙古自治区": "Inner Mongolia", "辽宁省": "Liaoning", "吉林省": "Jilin", "黑龙江省": "Heilongjiang",
    "上海市": "Shanghai", "江苏省": "Jiangsu", "浙江省": "Zhejiang", "安徽省": "Anhui",
    "福建省": "Fujian", "江西省": "Jiangxi", "山东省": "Shandong", "河南省": "Henan",
    "湖北省": "Hubei", "湖南省": "Hunan", "广东省": "Guangdong", "广西壮族自治区": "Guangxi",
    "海南省": "Hainan", "重庆市": "Chongqing", "四川省": "Sichuan", "贵州省": "Guizhou",
    "云南省": "Yunnan", "西藏自治区": "Tibet", "陕西省": "Shaanxi", "甘肃省": "Gansu",
    "青海省": "Qinghai", "宁夏回族自治区": "Ningxia", "新疆维吾尔自治区": "Xinjiang",
}

# Codes douaniers HS8 chinois clés (distinguant strictement concentré, APT, FeW, poudres et Mg)
GACC_HS8_PRODUCTS: dict[str, tuple[str, str]] = {
    "26110000": ("WO3_ores_and_concentrates_HS26110000", "Tungsten"),
    "28418010": ("APT_ammonium_paratungstate_HS28418010", "Tungsten"),
    "28259012": ("WO3_tungsten_trioxide_HS28259012", "Tungsten"),
    "72028010": ("FeW_ferrotungsten_HS72028010", "Tungsten"),
    "81011000": ("W_tungsten_powders_HS81011000", "Tungsten"),
    "28499020": ("WC_tungsten_carbides_HS28499020", "Tungsten"),
    "81041100": ("Mg_unwrought_998_HS81041100", "Magnesium"),
    "81041900": ("Mg_unwrought_other_HS81041900", "Magnesium"),
    "28469016": ("Dy_dysprosium_oxide_HS28469016", "Dysprosium"),
}


def _norm_province(raw_prov: str) -> str:
    txt = str(raw_prov or "").strip()
    if txt in GACC_PROVINCE_MAP:
        return GACC_PROVINCE_MAP[txt]
    for zh, en in GACC_PROVINCE_MAP.items():
        if zh[:2] in txt:
            return en
    cleaned = re.sub(r"\s*(Province|Municipality|Autonomous Region)$", "", txt, flags=re.IGNORECASE).strip()
    return cleaned


def normalize_gacc_customs_csv(path: str | Path, flow_direction: str = "export") -> pd.DataFrame:
    """Normalise un export CSV gratuit issu de `stats.customs.gov.cn` (ventilé par mois et par province).

    Gère les en-têtes anglais ou chinois du portail GACC et convertit les kilogrammes en tonnes
    lorsque l'unité déclarée est `千克` / `kg`.
    Attention : pour `26110000` (concentré de tungstène), la Chine est importatrice nette !
    """
    raw = pd.read_csv(path, encoding="utf-8-sig")
    if raw.empty:
        return pd.DataFrame()

    col_map = {str(c).strip().lower(): c for c in raw.columns}

    def find_col(*candidates: str):
        for cand in candidates:
            for k, orig in col_map.items():
                if cand in k:
                    return orig
        return None

    date_col = find_col("date of data", "数据年月", "year-month", "period", "date")
    hs_col = find_col("commodity code", "商品编码", "hs_code", "hscode", "code")
    prov_col = find_col("registration place", "收发货人注册地", "province", "location")
    qty_col = find_col("quantity", "第一数量", "数量", "netweight")
    unit_col = find_col("unit", "第一计量单位", "计量单位")

    if not (date_col and hs_col and qty_col):
        raise ValueError(f"Colonnes GACC requises introuvables dans {list(raw.columns)}")

    dates_str = raw[date_col].astype(str).str.strip().str.replace(r"[^0-9]", "", regex=True)
    dates = pd.to_datetime(dates_str.str[:6] + "01", format="%Y%m%d", errors="coerce")
    hs_codes = raw[hs_col].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    qty = pd.to_numeric(raw[qty_col].astype(str).str.replace(",", ""), errors="coerce")
    units_raw = raw[unit_col].astype(str).str.strip() if unit_col else pd.Series("kg", index=raw.index)

    is_kg = units_raw.str.lower().isin({"kg", "千克", "kilograms", "kilogram"})
    tonnes = qty.where(~is_kg, qty / 1000.0)
    final_unit = units_raw.where(~is_kg, "t")

    regions = raw[prov_col].map(_norm_province) if prov_col else pd.Series("China", index=raw.index)
    flow_tag = str(flow_direction).strip().lower()

    metrics = []
    minerals = []
    notes = []
    for code in hs_codes:
        base_name, mineral = GACC_HS8_PRODUCTS.get(code, (f"HS_{code}", "Unknown"))
        metrics.append(f"GACC_{flow_tag}_{base_name}")
        minerals.append(mineral)
        if code == "26110000" and flow_tag == "export":
            notes.append("ATTENTION: La Chine est importatrice nette de HS 2611; privilégier HS 28418010 (APT) et 72028010 (FeW) pour les exports.")
        else:
            notes.append(f"Flux douanier provincial GACC ({flow_tag}) ≠ production physique; soumis aux stocks et licences.")

    out = pd.DataFrame({
        "date": dates,
        "region": regions,
        "metric": metrics,
        "mineral": minerals,
        "value": tonnes,
        "unit": final_unit,
        "data_level": "trade_proxy",
        "available_at": (dates + pd.offsets.MonthEnd(0)) + pd.Timedelta(days=GACC_PUBLICATION_LAG_DAYS),
        "source": "General Administration of Customs of China (GACC)",
        "source_url": GACC_PORTAL_URL,
        "quality_note": notes,
    }).dropna(subset=["date", "value", "region"])

    group_cols = ["date", "region", "metric", "mineral", "unit", "data_level", "available_at", "source", "source_url", "quality_note"]
    out = out.groupby(group_cols, as_index=False)["value"].sum(min_count=1)
    return out.sort_values(["region", "metric", "date"]).reset_index(drop=True)
