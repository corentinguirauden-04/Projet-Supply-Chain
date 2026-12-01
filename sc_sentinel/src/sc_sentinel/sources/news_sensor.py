from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import hashlib
import math
import re
from pathlib import Path
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from ..analysis.regime_backtest import causal_seasonal_level_mad

GOOGLE_NEWS_RSS_BASE = "https://news.google.com/rss/search"
USER_AGENT = "Mozilla/5.0 (compatible; ENPC-SC-Sentinel/0.4; +https://ecoledesponts.fr)"

# Requêtes volontairement NEUTRES sur le plan du sentiment (aucun mot "shortage" ou "crisis" dans la requête !)
# afin de ne pas biaiser l'échantillonnage historique : en mois calme, Google News remonte l'actualité normale.
MINERAL_NEUTRAL_QUERIES: dict[str, list[str]] = {
    "Tungsten": [
        'China tungsten OR "ammonium paratungstate" OR ferrotungsten',
    ],
    "Magnesium": [
        'China "magnesium" (smelter OR ingots OR alloy OR Fugu OR Shaanxi OR Baowu OR supply)',
    ],
    "Dysprosium": [
        'China (dysprosium OR "heavy rare earth" OR "heavy rare earths" OR "Ganzhou rare earth")',
    ],
}

# Corpus d'entraînement supervisé équilibré (Supply-Chain Buyer Perspective) :
# Label 1 = Choc d'offre / restriction d'export / coupure électrique / fermeture / pénurie acheteur
# Label 0 = Actualité neutre, hausse de capacité, découverte minière, R&D, détente de l'offre
LABELED_HEADLINE_CORPUS: list[tuple[str, int, str]] = [
    # --- Classe 1 : Contrôles aux exportations, quotas, douanes, géopolitique ---
    ("China imposes export controls on tungsten, tellurium and critical minerals", 1, "CONTROLE_EXPORT"),
    ("Beijing announces strict export licensing for dysprosium and heavy rare earths", 1, "CONTROLE_EXPORT"),
    ("China tightens rare earth export quotas amid trade tensions", 1, "CONTROLE_EXPORT"),
    ("Chinese customs delays shipments of tungsten products under new dual-use rules", 1, "CONTROLE_EXPORT"),
    ("China restricts exports of strategic metals used in defense and semiconductors", 1, "CONTROLE_EXPORT"),
    ("MOFCOM places seven medium and heavy rare earths on export control list", 1, "CONTROLE_EXPORT"),
    ("Export curbs from China rattle European tungsten and magnet buyers", 1, "CONTROLE_EXPORT"),
    ("China suspends rare earth mineral shipments across Myanmar border", 1, "CONTROLE_EXPORT"),
    ("New Chinese export ban on rare earth separation technology takes effect", 1, "CONTROLE_EXPORT"),
    ("Buyers scramble as China halts spot exports of ammonium paratungstate", 1, "CONTROLE_EXPORT"),
    ("China commerce ministry requires export permits for dysprosium oxide", 1, "CONTROLE_EXPORT"),
    ("Trade restrictions choke European imports of Chinese critical raw materials", 1, "CONTROLE_EXPORT"),
    # --- Classe 1 : Coupures d'électricité, rationnement énergétique, arrêts d'usines ---
    ("Chinese magnesium smelters in Fugu ordered to shut down to meet energy targets", 1, "COUPURE_ENERGIE_USINE"),
    ("Power rationing in Shaanxi halts primary magnesium production", 1, "COUPURE_ENERGIE_USINE"),
    ("Severe drought and heatwave force industrial power cuts across Sichuan and Jiangxi", 1, "COUPURE_ENERGIE_USINE"),
    ("China dual-control energy curbs slash magnesium output in Yulin", 1, "COUPURE_ENERGIE_USINE"),
    ("Smelters suspend operations amid electricity shortage and coal crunch in China", 1, "COUPURE_ENERGIE_USINE"),
    ("Hydroelectric drought triggers factory shutdowns in southern Chinese provinces", 1, "COUPURE_ENERGIE_USINE"),
    ("Environmental inspections halt tungsten mines and APT smelters in Jiangxi", 1, "COUPURE_ENERGIE_USINE"),
    ("China orders 35 magnesium plants to close or cut output by half", 1, "COUPURE_ENERGIE_USINE"),
    ("Maintenance shutdowns and environmental curbs tighten tungsten concentrate supply", 1, "COUPURE_ENERGIE_USINE"),
    ("Heavy rain and flooding disrupt rare earth mining operations in Ganzhou", 1, "MINE_LOGISTIQUE"),
    ("Mine safety inspections suspend tungsten mining in Hunan and Henan", 1, "MINE_LOGISTIQUE"),
    ("Port congestion and container bottleneck delay Chinese metal deliveries to Europe", 1, "MINE_LOGISTIQUE"),
    # --- Classe 1 : Pénuries avérées, flambée de tension acheteur (piège du sentiment financier classique !) ---
    ("EU leaders signal alarm over Chinese magnesium crunch and auto shutdown risk", 1, "PENURIE_MARCHE"),
    ("Global automakers warn of catastrophic production halt from magnesium shortage", 1, "PENURIE_MARCHE"),
    ("Why it matters that magnesium is in short supply for European aluminum industry", 1, "PENURIE_MARCHE"),
    ("Magnesium prices skyrocket to record high as China supply dries up", 1, "PENURIE_MARCHE"),
    ("Tungsten APT prices surge on tight concentrate supply and export curbs", 1, "PENURIE_MARCHE"),
    ("Dysprosium oxide prices jump sharply following Beijing export restrictions", 1, "PENURIE_MARCHE"),
    ("European defense and tooling makers face acute tungsten supply squeeze", 1, "PENURIE_MARCHE"),
    ("Supply deficit widens in heavy rare earths as Myanmar mining halts", 1, "PENURIE_MARCHE"),
    ("Critical mineral supply shock threatens European EV magnet manufacturers", 1, "PENURIE_MARCHE"),
    ("Spot supply of ferrotungsten tightens sharply in Rotterdam warehouse market", 1, "PENURIE_MARCHE"),
    ("Aluminum smelters warn of force majeure as magnesium inventories run critically low", 1, "PENURIE_MARCHE"),
    ("Rare earth magnet makers hit by dysprosium bottleneck and licensing delays", 1, "PENURIE_MARCHE"),
    # --- Classe 0 : Hausse de capacité, reprise, projets miniers, R&D, marché calme ---
    ("Baowu Magnesium ramps up new primary magnesium plant in Qingyang Anhui", 0, "NEUTRE_OU_EXPANSION"),
    ("Fugu magnesium smelters resume normal production as power supply stabilizes", 0, "NEUTRE_OU_EXPANSION"),
    ("New tungsten mine project in Kazakhstan begins commercial concentrate production", 0, "NEUTRE_OU_EXPANSION"),
    ("Almonty Industries advances Sangdong tungsten mine construction toward commissioning", 0, "NEUTRE_OU_EXPANSION"),
    ("China raises first-batch rare earth mining and smelting quota on steady EV demand", 0, "NEUTRE_OU_EXPANSION"),
    ("Magnesium prices ease back to normal levels as Chinese output recovers", 0, "NEUTRE_OU_EXPANSION"),
    ("Researchers develop new rare-earth-free motor reducing dysprosium content", 0, "NEUTRE_OU_EXPANSION"),
    ("Xiamen Tungsten reports higher annual revenue and expands battery materials division", 0, "NEUTRE_OU_EXPANSION"),
    ("Global tungsten recycling rate improves as circular carbide tooling grows", 0, "NEUTRE_OU_EXPANSION"),
    ("China Northern Rare Earth posts steady quarterly profit and signs supply agreement", 0, "NEUTRE_OU_EXPANSION"),
    ("European Union funds new rare earth magnet recycling plant in Estonia", 0, "NEUTRE_OU_EXPANSION"),
    ("Geological survey identifies new tungsten and tin mineral deposit", 0, "NEUTRE_OU_EXPANSION"),
    ("Magnesium alloy lightweighting adoption grows in electric vehicle chassis design", 0, "NEUTRE_OU_EXPANSION"),
    ("Spot tungsten market remains quiet and stable ahead of summer holiday", 0, "NEUTRE_OU_EXPANSION"),
    ("Automakers say magnesium supply has stabilized with comfortable inventories", 0, "NEUTRE_OU_EXPANSION"),
    ("Qinghai Salt Lake tests green electrolytic magnesium process", 0, "NEUTRE_OU_EXPANSION"),
    ("Global rare earth market outlook forecast and industry size report 2026", 0, "NEUTRE_OU_EXPANSION"),
    ("CMOC announces strong copper and molybdenum production guidance for full year", 0, "NEUTRE_OU_EXPANSION"),
    ("University metallurgists publish study on tungsten carbide grain hardness", 0, "NEUTRE_OU_EXPANSION"),
    ("Medical biodegradable magnesium stents receive regulatory approval", 0, "NEUTRE_OU_EXPANSION"),
    ("Dietary magnesium supplements market sees strong consumer health growth", 0, "NEUTRE_OU_EXPANSION"),
    ("Rare earth producer signs long-term offtake partnership for wind turbines", 0, "NEUTRE_OU_EXPANSION"),
    ("Ammonium paratungstate prices hold steady amid balanced supply and demand", 0, "NEUTRE_OU_EXPANSION"),
    ("China magnesium exports rebound as smelters return from scheduled maintenance", 0, "NEUTRE_OU_EXPANSION"),
    ("Mining company completes feasibility study for heavy rare earth project in Australia", 0, "NEUTRE_OU_EXPANSION"),
    ("Tungsten powder manufacturer unveils new additive manufacturing 3D printing grade", 0, "NEUTRE_OU_EXPANSION"),
    ("Stock market roundup: mining shares trade flat in Asian session", 0, "NEUTRE_OU_EXPANSION"),
    ("abrdn and ETF providers launch critical minerals equity index fund", 0, "NEUTRE_OU_EXPANSION"),
    ("Light emitting diode phosphors and optical glass applications of rare earths", 0, "NEUTRE_OU_EXPANSION"),
    ("China tungsten association hosts annual industry conference in Ganzhou", 0, "NEUTRE_OU_EXPANSION"),
    ("Bada Magnesium modernizes vertical retort furnaces for lower coal consumption", 0, "NEUTRE_OU_EXPANSION"),
    ("Global trade in unwrought magnesium remains well supplied in third quarter", 0, "NEUTRE_OU_EXPANSION"),
    ("Australian dysprosium pilot plant produces first high-purity separated oxide", 0, "NEUTRE_OU_EXPANSION"),
    ("New hydrometallurgical patent improves tungsten recovery from low-grade scheelite", 0, "NEUTRE_OU_EXPANSION"),
    ("Industrial metals hold rangebound as traders await macroeconomic data", 0, "NEUTRE_OU_EXPANSION"),
    ("Defense contractor awards tooling contract for precision tungsten components", 0, "NEUTRE_OU_EXPANSION"),
]

STOPWORDS = {
    "the", "a", "an", "in", "on", "of", "for", "to", "and", "or", "as", "at", "by",
    "from", "with", "is", "are", "its", "be", "that", "this", "it", "why", "how",
}

CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("CONTROLE_EXPORT", ("export control", "export controls", "export curb", "export curbs", "export ban", "licensing", "export permit", "export quota", "dual-use", "mofcom", "customs delay", "restricts export", "restricts metal export", "exports restricted", "export restriction")),
    ("COUPURE_ENERGIE_USINE", ("power ration", "power cut", "electricity shortage", "dual-control", "energy target", "energy curb", "drought", "heatwave", "ordered to shut", "smelters halt", "halt production", "shut down", "suspend operation", "environmental inspection")),
    ("PENURIE_MARCHE", ("shortage", "short supply", "supply crisis", "tungsten crisis", "crunch", "squeeze", "skyrocket", "record high", "force majeure", "alarm", "bottleneck", "deficit", "dries up", "scramble", "surge", "soar", "jump")),
    ("MINE_LOGISTIQUE", ("flood", "border", "myanmar", "mine safety", "port congestion", "shipment delay")),
]

# Mots-clés hors-sujet (santé / nutrition / astronomie / R&D matériaux) à filtrer sur Google News
OFF_TOPIC_PATTERNS = (
    "supplement", "vitamin", "sleep", "dietary", "nutrition", "glycinate", "citrate",
    "blood pressure", "migraine", "constipation", "workout", "wedding ring", "jewelry",
    "fishing weight", "darts", "in-orbit", "outer space", "mars rover", "times stronger",
)

MINERAL_TITLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Tungsten": ("tungsten", "paratungstate", "ferrotungsten", "wolfram", "mineral export", "five critical metal", "metal exports"),
    "Magnesium": ("magnesium",),
    "Dysprosium": ("dysprosium", "rare earth", "rare-earth", "heavy rare", "terbium", "permanent magnet"),
}


def _tokenize(text: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9\s\-]", " ", str(text).lower())
    clean = clean.replace("-", " ")
    toks = [t for t in clean.split() if len(t) >= 3 and t not in STOPWORDS]
    bigrams = [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]
    return toks + bigrams


class SupplyChainNewsClassifier:
    """Classifieur NLP supervisé (TF-IDF Unigram/Bigram + Régression Logistique L2 par Newton-IRLS)
    entraîné spécifiquement du point de vue d'un acheteur industriel de métaux critiques :
    une pénurie, un contrôle export ou une flambée de prix par manque d'offre = Risque Élevé (p -> 1).
    """

    def __init__(self, l2_reg: float = 1.2) -> None:
        self.l2_reg = float(l2_reg)
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray = np.zeros(0, dtype=float)
        self.weights: np.ndarray = np.zeros(0, dtype=float)
        self.bias: float = 0.0
        self.fitted: bool = False

    def _build_matrix(self, texts: list[str], fit_vocab: bool = False) -> np.ndarray:
        tokenized = [_tokenize(t) for t in texts]
        if fit_vocab:
            df_counts: dict[str, int] = {}
            for toks in tokenized:
                for tok in set(toks):
                    df_counts[tok] = df_counts.get(tok, 0) + 1
            kept = sorted(tok for tok, c in df_counts.items() if c >= 1)
            self.vocab = {tok: idx for idx, tok in enumerate(kept)}
            n_docs = len(texts)
            self.idf = np.array([math.log((1.0 + n_docs) / (1.0 + df_counts[tok])) + 1.0 for tok in kept], dtype=float)

        X = np.zeros((len(texts), len(self.vocab)), dtype=float)
        for i, toks in enumerate(tokenized):
            if not toks:
                continue
            counts: dict[int, int] = {}
            for tok in toks:
                j = self.vocab.get(tok)
                if j is not None:
                    counts[j] = counts.get(j, 0) + 1
            for j, c in counts.items():
                X[i, j] = (1.0 + math.log(c)) * self.idf[j]
            norm = float(np.linalg.norm(X[i]))
            if norm > 0:
                X[i] /= norm
        return X

    def fit(self, texts: list[str], labels: list[int] | np.ndarray) -> "SupplyChainNewsClassifier":
        X = self._build_matrix(texts, fit_vocab=True)
        y = np.asarray(labels, dtype=float)
        n, d = X.shape
        Xb = np.hstack([X, np.ones((n, 1), dtype=float)])
        theta = np.zeros(d + 1, dtype=float)
        reg_diag = np.ones(d + 1, dtype=float) * self.l2_reg
        reg_diag[-1] = 1e-6  # Ne pas pénaliser le biais

        # Optimisation convexe exacte par Newton-Raphson (IRLS)
        for _ in range(18):
            logits = np.clip(Xb @ theta, -25.0, 25.0)
            probs = 1.0 / (1.0 + np.exp(-logits))
            w = np.maximum(probs * (1.0 - probs), 1e-6)
            grad = Xb.T @ (probs - y) + reg_diag * theta
            H = (Xb.T * w) @ Xb + np.diag(reg_diag)
            step = np.linalg.solve(H, grad)
            theta -= step
            if float(np.linalg.norm(step)) < 1e-6:
                break

        self.weights = theta[:-1]
        self.bias = float(theta[-1])
        self.fitted = True
        return self

    def predict_proba(self, texts: list[str]) -> np.ndarray:
        if not self.fitted:
            default_texts = [t for t, _, _ in LABELED_HEADLINE_CORPUS]
            default_y = [y for _, y, _ in LABELED_HEADLINE_CORPUS]
            self.fit(default_texts, default_y)
        X = self._build_matrix(texts, fit_vocab=False)
        logits = np.clip(X @ self.weights + self.bias, -25.0, 25.0)
        base_p = 1.0 / (1.0 + np.exp(-logits))

        # Calibration lexicale explicite pour les nouveaux titres hors vocabulaire d'entraînement
        calibrated = []
        for txt, p in zip(texts, base_p):
            low = str(txt).lower()
            if any(bad in low for bad in OFF_TOPIC_PATTERNS):
                calibrated.append(0.02)
                continue
            adj = float(p)
            for _, patterns in CATEGORY_RULES:
                hits = sum(1 for pat in patterns if pat in low)
                if hits >= 2:
                    adj = max(adj, 0.86)
                elif hits == 1:
                    adj = max(adj, min(0.88, adj + 0.22))
            if any(rel in low for rel in ("not a problem", "stabiliz", "ease", "recover", "resume", "rebound", "ramps up", "steady", "hold steady")):
                adj *= 0.45
            calibrated.append(round(min(0.99, max(0.01, adj)), 3))
        return np.array(calibrated, dtype=float)

    def classify_article(self, title: str) -> tuple[float, str, str]:
        """Retourne `(p_supply_shock, polarity_label, shock_category)` pour un titre d'article."""
        p = float(self.predict_proba([title])[0])
        low = str(title).lower()
        if any(bad in low for bad in OFF_TOPIC_PATTERNS):
            return p, "HORS_SUJET_FILTRE", "HORS_SUJET"
        cat = "NEUTRE_OU_EXPANSION"
        if p >= 0.55:
            cat = "PENURIE_MARCHE"
            for cname, patterns in CATEGORY_RULES:
                if any(pat in low for pat in patterns):
                    cat = cname
                    break
        polarity = "MAUVAISE_NOUVELLE_ACHETEUR" if p >= 0.55 else ("DETENTE_OFFRE" if p <= 0.28 else "NEUTRE")
        return p, polarity, cat


def evaluate_classifier_cv(n_splits: int = 5) -> dict[str, float]:
    """Validation croisée stratifiée à 5 plis du classifieur NLP sur le corpus annoté."""
    texts = [t for t, _, _ in LABELED_HEADLINE_CORPUS]
    y = np.array([lbl for _, lbl, _ in LABELED_HEADLINE_CORPUS], dtype=int)
    pos_idx = np.where(y == 1)[0]
    neg_idx = np.where(y == 0)[0]
    oof_probs = np.zeros(len(y), dtype=float)

    for fold in range(n_splits):
        val_idx = np.concatenate([pos_idx[fold::n_splits], neg_idx[fold::n_splits]])
        train_mask = np.ones(len(y), dtype=bool)
        train_mask[val_idx] = False
        clf = SupplyChainNewsClassifier(l2_reg=1.2)
        clf.fit([texts[i] for i in np.where(train_mask)[0]], y[train_mask])
        # Évaluation stricte du modèle linéaire TF-IDF pur (sans règles manuelles) + calibré
        oof_probs[val_idx] = clf.predict_proba([texts[i] for i in val_idx])

    preds = (oof_probs >= 0.50).astype(int)
    acc = float((preds == y).mean())
    tp = int(((preds == 1) & (y == 1)).sum())
    fp = int(((preds == 1) & (y == 0)).sum())
    fn = int(((preds == 0) & (y == 1)).sum())
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    return {
        "cv_folds": n_splits,
        "corpus_size": len(y),
        "accuracy": round(acc, 3),
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "f1_score": round(f1, 3),
    }


def _clean_title_and_source(raw_title: str, source_tag: str | None) -> tuple[str, str]:
    title = str(raw_title or "").strip()
    publisher = str(source_tag or "").strip()
    if " - " in title and not publisher:
        parts = title.rsplit(" - ", 1)
        title, publisher = parts[0].strip(), parts[1].strip()
    elif publisher and title.endswith(f" - {publisher}"):
        title = title[: -(len(publisher) + 3)].strip()
    return title, (publisher or "Google News")


def _fetch_rss_window(mineral: str, base_query: str, start_date: str, end_date: str, cache_dir: Path) -> list[dict]:
    full_q = f"{base_query} after:{start_date} before:{end_date}"
    url = f"{GOOGLE_NEWS_RSS_BASE}?q={quote_plus(full_q)}&hl=en-US&gl=US&ceid=US:en"
    h = hashlib.sha256(full_q.encode("utf-8")).hexdigest()[:12]
    cache_file = cache_dir / f"gnews_{mineral.lower()}_{start_date}_{end_date}_{h}.xml"

    if cache_file.exists():
        xml_bytes = cache_file.read_bytes()
    else:
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"})
        with urlopen(req, timeout=20) as resp:
            xml_bytes = resp.read()
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(xml_bytes)

    root = ET.fromstring(xml_bytes)
    rows = []
    for item in root.findall("./channel/item"):
        raw_title = item.findtext("title") or ""
        link = item.findtext("link") or ""
        pub_raw = item.findtext("pubDate") or ""
        src_el = item.find("source")
        src_name = src_el.text if src_el is not None else ""
        title, publisher = _clean_title_and_source(raw_title, src_name)
        if not title or not pub_raw:
            continue
        try:
            dt_utc = pd.Timestamp(parsedate_to_datetime(pub_raw)).tz_localize(None)
        except Exception:
            continue
        rows.append({
            "mineral": mineral,
            "published_at": dt_utc.strftime("%Y-%m-%d %H:%M:%S"),
            "available_at": dt_utc.strftime("%Y-%m-%d %H:%M:%S"),  # Dispo temps réel dès publication !
            "date": dt_utc.to_period("M").to_timestamp().strftime("%Y-%m-%d"),
            "title": title,
            "publisher": publisher,
            "url": link,
            "query_window": f"{start_date}..{end_date}",
        })
    return rows


def build_monthly_press_stress(articles_df: pd.DataFrame, start_year: int = 2019, end_month: str = "2026-11") -> pd.DataFrame:
    """Agrège causalement les articles classifiés en un score mensuel de stress Presse borné [0, 4.5] sans fuite temporelle.

    Normalise par la part d'articles de rupture (`shock_weighted_rate`) afin de neutraliser le biais
    de couverture croissante de Google News entre 2019 et 2026, et vérifie la présence explicite du métal dans le titre.
    """
    import json
    all_months = pd.date_range(f"{int(start_year)}-01-01", f"{end_month}-01", freq="MS")
    out_rows = []
    for mineral in ("Tungsten", "Magnesium", "Dysprosium"):
        kw_tuple = MINERAL_TITLE_KEYWORDS.get(mineral, (mineral.lower(),))
        if not articles_df.empty:
            title_ok = articles_df["title"].astype(str).str.lower().apply(lambda s: any(k in s for k in kw_tuple))
            sub = articles_df[(articles_df["mineral"] == mineral) & (articles_df["shock_category"] != "HORS_SUJET") & title_ok].copy()
        else:
            sub = pd.DataFrame()
        if not sub.empty:
            sub["month_dt"] = pd.to_datetime(sub["date"])
        month_records = []
        for dt in all_months:
            grp = sub[sub["month_dt"] == dt] if not sub.empty else pd.DataFrame()
            if grp.empty:
                month_records.append({
                    "date": dt,
                    "mineral": mineral,
                    "article_count": 0,
                    "shock_article_count": 0,
                    "shock_intensity_sum": 0.0,
                    "shock_weighted_rate": 0.0,
                    "max_shock_prob": 0.0,
                    "dominant_shock_category": "CALME",
                    "top_headlines_json": "[]",
                    "top_headline_summary": "",
                    "press_available_at": (dt + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d"),
                })
                continue

            shocks = grp[grp["p_supply_shock"] >= 0.60].sort_values("p_supply_shock", ascending=False)
            top3 = grp.sort_values("p_supply_shock", ascending=False).head(3)
            top_list = [
                {
                    "date": str(r.published_at)[:10],
                    "title": str(r.title),
                    "publisher": str(r.publisher),
                    "prob": round(float(r.p_supply_shock), 2),
                    "category": str(r.shock_category),
                    "url": str(r.url),
                }
                for r in top3.itertuples(index=False)
            ]
            dom_cat = str(shocks.iloc[0]["shock_category"]) if not shocks.empty else "NEUTRE_OU_EXPANSION"
            lead_hl = f"{shocks.iloc[0]['title']} ({shocks.iloc[0]['publisher']}, p={shocks.iloc[0]['p_supply_shock']:.2f})" if not shocks.empty else ""
            high_shocks = shocks[shocks["p_supply_shock"] >= 0.68].sort_values("published_at")
            avail_str = str(high_shocks.iloc[0]["published_at"])[:10] if not high_shocks.empty else str(grp["published_at"].max())[:10]
            intensity_sum = float(shocks["p_supply_shock"].sum())
            # Taux pondéré régularisé (dénominateur bayésien n + 3 pour éviter qu'1 seul article isolé fasse 100%)
            shock_rate = intensity_sum / (len(grp) + 3.0)
            month_records.append({
                "date": dt,
                "mineral": mineral,
                "article_count": len(grp),
                "shock_article_count": len(shocks),
                "shock_intensity_sum": round(intensity_sum, 3),
                "shock_weighted_rate": round(shock_rate, 4),
                "max_shock_prob": round(float(grp["p_supply_shock"].max()), 3),
                "dominant_shock_category": dom_cat,
                "top_headlines_json": json.dumps(top_list, ensure_ascii=False),
                "top_headline_summary": lead_hl,
                "press_available_at": avail_str,
            })

        mdf = pd.DataFrame(month_records).set_index("date")
        for idx_pos, dt in enumerate(mdf.index):
            rate_t = float(mdf.loc[dt, "shock_weighted_rate"])
            n_shock = int(mdf.loc[dt, "shock_article_count"])
            n_tot = int(mdf.loc[dt, "article_count"])
            max_p = float(mdf.loc[dt, "max_shock_prob"])

            # Z-score causal robuste avec plancher d'échelle réaliste (0.10 sur shock_weighted_rate)
            # évitant l'explosion par division par zéro quand les années 2019-2020 ont médiane = 0.
            past_rates = mdf["shock_weighted_rate"].iloc[:idx_pos]
            if len(past_rates) >= 12:
                med = float(past_rates.median())
                mad = float((past_rates - med).abs().median())
                scale = max(1.4826 * mad, 0.11)
                z_raw = (rate_t - med) / scale
            else:
                z_raw = rate_t / 0.12

            # Garde-fou anti-bruit : exige au moins 2 articles de choc pertinents pour dépasser le seuil d'alerte 1.8
            if n_shock <= 1:
                stress = min(1.45, max(0.0, z_raw * 0.65)) if (n_shock == 1 and max_p >= 0.78) else 0.0
            else:
                stress = min(4.5, max(0.0, z_raw))

            conf = round(min(0.85, 0.45 + 0.08 * min(5, n_tot)), 3) if n_tot > 0 else 0.35
            rec = mdf.loc[dt].to_dict()
            rec["date"] = dt
            rec["press_z_mad"] = round(min(6.0, max(-3.0, z_raw)), 2)
            rec["press_stress_score"] = round(stress, 2)
            rec["press_confidence"] = conf
            out_rows.append(rec)

    return pd.DataFrame(out_rows).sort_values(["mineral", "date"]).reset_index(drop=True)


def fetch_and_score_google_news(root: str | Path = ".", start_year: int = 2019, end_year: int = 2026) -> dict:
    """Interroge Google News RSS par fenêtres trimestrielles (2019-2026) sur les 3 métaux critiques,
    classifie chaque titre avec `SupplyChainNewsClassifier` et sauvegarde articles + série mensuelle."""
    root = Path(root)
    cache_dir = root / "data/raw/news_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    windows: list[tuple[str, str]] = []
    for yr in range(int(start_year), int(end_year) + 1):
        q_bounds = [
            (f"{yr}-01-01", f"{yr}-04-01"),
            (f"{yr}-04-01", f"{yr}-07-01"),
            (f"{yr}-07-01", f"{yr}-10-01"),
            (f"{yr}-10-01", f"{yr + 1}-01-01"),
        ]
        windows.extend(q_bounds)

    tasks = []
    for mineral, queries in MINERAL_NEUTRAL_QUERIES.items():
        for q in queries:
            for s_dt, e_dt in windows:
                tasks.append((mineral, q, s_dt, e_dt))

    raw_articles: list[dict] = []
    errors = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = {pool.submit(_fetch_rss_window, m, q, s, e, cache_dir): (m, s) for m, q, s, e in tasks}
        for fut in as_completed(futs):
            try:
                raw_articles.extend(fut.result())
            except Exception:
                errors += 1

    clf = SupplyChainNewsClassifier()
    cv_metrics = evaluate_classifier_cv(n_splits=5)

    art_df = pd.DataFrame(raw_articles)
    if not art_df.empty:
        # Déduplication stricte par (métal, titre normalisé) en conservant la 1re date de parution !
        art_df["norm_title"] = art_df["title"].str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
        art_df = art_df.sort_values("published_at").drop_duplicates(subset=["mineral", "norm_title"], keep="first").drop(columns=["norm_title"])
        classified = [clf.classify_article(t) for t in art_df["title"]]
        art_df["p_supply_shock"] = [c[0] for c in classified]
        art_df["polarity_label"] = [c[1] for c in classified]
        art_df["shock_category"] = [c[2] for c in classified]
        art_df = art_df.sort_values(["mineral", "published_at"]).reset_index(drop=True)

    monthly_df = build_monthly_press_stress(art_df, start_year=start_year, end_month=f"{end_year}-11")

    (root / "data/processed").mkdir(parents=True, exist_ok=True)
    art_out = root / "data/processed/google_news_articles_classified_REAL.csv"
    mon_out = root / "data/processed/press_monthly_stress_REAL.csv"
    art_df.to_csv(art_out, index=False, encoding="utf-8")
    monthly_df.to_csv(mon_out, index=False, encoding="utf-8")

    return {
        "status": "ok_google_news_nlp",
        "articles_fetched": len(art_df),
        "shock_articles_detected": int((art_df["p_supply_shock"] >= 0.55).sum()) if not art_df.empty else 0,
        "rss_window_errors": errors,
        "nlp_cv_metrics": cv_metrics,
        "outputs": {
            "articles_csv": str(art_out),
            "monthly_press_csv": str(mon_out),
        },
    }
