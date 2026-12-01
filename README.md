# Supply Chain Sentinel — Détection Précoce de Ruptures sur les Métaux Critiques (W · Mg · Dy)

> **Projet 3A Data Science — École nationale des ponts et chaussées (ENPC)**  
> *Chaire Supply Chain du Futur (ENPC / CIL)*  
> **Filières étudiées :** Tungstène (`W`), Magnésium (`Mg`) et Dysprosium / Terres Rares Lourdes (`Dy`)  
> **Contrainte centrale :** **100 % Open Data gratuit** (zéro abonnement payant) et **causalité temporelle stricte (`available_at`)**.

---

## 1. Objectif du projet

Anticiper les perturbations physiques (rationnements électriques, sécheresses hydroélectriques, arrêts de fours) et réglementaires (licences et contrôles chinois à l'exportation) affectant l'approvisionnement européen en **métaux critiques**, **avant** qu'elles ne se matérialisent dans les statistiques douanières européennes (publiées avec ~45 jours de retard après 30 à 45 jours de transit maritime).

Le projet adopte une posture **Human-in-the-Loop** destinée à un acheteur industriel : pointer *où* et *pourquoi* une tension apparaît, quantifier le risque historique de **baisse de volume** vs **flambée de prix (`€/t`)**, et fournir un **dossier d'enquête vérifiable** plutôt qu'une boîte noire automatisée.

---

## 2. Architecture multi-sources (4 capteurs amont + vérité aval)

```text
[1. Énergie]   Ember China Subnational (31 provinces, MWh/TWh Coal & Hydro) ──┐
[2. Satellite] Microsoft Planetary Computer (Landsat-8/9 Thermique & S2 L2A) ─┤──▶ Moteur de Fusion
[3. Ports AIS] IMF PortWatch (tonnage export Tianjin/Qingdao/Xiamen/Guangzhou)┤    SC Sentinel (/100)
[4. Presse]    Google News RSS + Classifieur NLP supervisé (F1 = 0.90) ───────┘    + Confiance Noisy-OR
                                                                                          │
                                                                                          ▼
[Vérité Aval]  Eurostat Comext DS-045409 (Tonnes livrées UE-27 & Prix €/t) ◀──── Arbre CART interprétable
               + Dépendance réelle UE à la Chine (CN vs EXT_EU27_2020)           (Volume vs Prix, Walk-Forward)
```

### Points méthodologiques clés
- **Détecteurs causaux robustes sans fuite du futur** : Z-scores robustes par médiane / MAD en fenêtre croissante stricte ($\tau < t$), neutralisation du Nouvel An Lunaire (Jan+Fév) et détecteur saisonnier de part hydroélectrique (`% Hydro`) pour déjouer le *paradoxe canicule* (ex. août 2022 au Yangtsé où la demande de climatisation masque la pénurie industrielle).
- **Computer Vision / Télédétection satellitaire (`IAMI`)** : extraction sur **polygones OSM vérifiés** (`verified_polygon`), normalisation différentielle $\Delta T_{\text{four}} - \Delta T_{\text{rural}}$ sur Landsat thermique (Fugu) et **masque physique neige/nuage local (`NDSI`)** sur Sentinel-2 L2A éliminant les faux positifs hivernaux.
- **Capteur Presse orienté acheteur (`news_sensor.py`)** : collecte historique 2019–2026 par requêtes trimestrielles neutres (1 440 vrais articles) + Régression Logistique L2 TF-IDF entraînée du point de vue acheteur (`F1 = 0.90` en validation croisée 5 plis), évitant le piège du sentiment financier classique où *"prices skyrocket"* serait vu comme positif.
- **Agrégation de confiance probabiliste (*Noisy-OR*)** : la convergence de $\ge 2$ capteurs indépendants sur $[t-1, t]$ augmente la confiance globale jusqu'à `0,95` tout en réduisant le volume brut d'alertes de **-64 % à -93 %**.

---

## 3. Résultats clés sur données réelles (2019–2026)

### A. Validation sur 6 crises historiques majeures (Rappel = `6/6`, Gain moyen = `+100,5 jours` avant Eurostat)

| Crise historique réelle | Métal | Type de choc | 1er capteur déclenchant (`available_at`) | Creux réel livré UE / Pic Prix `€/t` | Gain vs Eurostat |
|---|---|---|---|---|---:|
| **Dual-Control Fugu / Yulin (09/2021)** | Magnésium | Physique (Énergie + Fours) | Satellite Landsat (`2021-10-01`) | `8 955 t` (10/21) · **`5 991 €/t`** (+180 %) | **`+75 j`** |
| **Tensions printemps 2022 (03/2022)** | Magnésium | Physique (Énergie + Fours) | Satellite Landsat (`2022-03-17`) | `11 649 t` (06/22) | **`+150 j`** |
| **Sécheresse hydro Yangtsé (08/2022)** | Tungstène | Physique (`% Hydro`) | Énergie Ember (`2022-09-25`) | `0,1 t` APT/W (08/22, -100 %) | **`+20 j`** |
| **Contrôles MOFCOM W/APT (02/2025)** | Tungstène | Réglementaire (Export) | Presse Google News NLP (`2025-02-04`) | `41,8 t` (02/25, -48 %) | **`+69 j`** |
| **Licences MOFCOM Dy/HREE (04/2025)** | Dysprosium | Réglementaire (Export) | Presse Google News NLP (`2025-04-04`) | `4,2 t` (08/25, -86 %) · **`271 508 €/t`** | **`+194 j`** |
| **Pénurie record APT (01–06/2026)** | Tungstène | Réglementaire + Pénurie | Énergie + Presse NLP (`2026-01-09`) | **`0,0 t`** (02/26) · **`224 265 €/t`** (+616 %) | **`+95 j`** |

### B. Arbre de Décision Interprétable (`CART`, Volume $\le -20\%$ OU Prix `€/t` $\ge +25\%$ sur `[t+1..t+3]`)
- **Taux de base (255 mois)** : `42,7 %` (Baisse volume `29,8 %` · Flambée prix `23,9 %`).
- **Feuille d'alerte maximale (`Note >= 66/100`, $n=16$)** : **`87,5 %` de Choc Aval (`14/16`, lift `2,05×`)** — *Double Choc* (`Baisse volume : 56,2 %`, variation typique `-29,4 %` · `Hausse prix : 50,0 %`, variation typique `+19,9 %`).
- **Preuve de l'intérêt de la corroboration** : entre `45` et `66/100`, une alerte électrique isolée (`Ember >= 1,9σ`) retombe à **`35,7 %`** (au niveau de la zone calme `36,0 %`), contre **`77,3 %`** lorsque le signal provient du Satellite, des Ports ou de la Presse.

### C. Dépendance européenne réelle à la Chine (Eurostat 2025–2026) & 162 sites mondiaux
- **Magnésium** : **96,6 %** d'importations UE depuis la Chine (`30` sites Chine · `14` alternatives Hors-Chine)
- **Dysprosium / Terres Rares (`HS6 280530`)** : **97,3 %** (`35` sites Chine · `24` alternatives Hors-Chine)
- **Tungstène (`CN8 284180 + 810110`)** : **75,7 %** (`32` sites Chine · `27` alternatives Hors-Chine, dont *Nui Phao* suivi par Sentinel-2)

---

## 4. Ouvrir la plateforme web interactive (v3)

La plateforme web est **100 % autonome** (Leaflet embarqué en local, fonds Esri/OSM sans clé API, bundle pré-calculé de 162 sites × 94 mois) :

1. **Méthode recommandée (Windows)** : double-cliquer sur **`sc_sentinel/webapp/lancer_site.bat`** (démarre un serveur local sur `http://127.0.0.1:8765/index.html`).
2. **Ou en ligne de commande (Windows / macOS / Linux)** :
   ```bash
   cd sc_sentinel/webapp
   python -m http.server 8765
   # Puis ouvrir http://127.0.0.1:8765/index.html
   ```
3. **4 onglets disponibles** :
   - **Tour de Contrôle** : carte mondiale des 162 sites (cercles Chine / losanges Hors-Chine), curseur temporel `2019–2026`, raccourcis crises en 1 clic, double graphe interactif *Risque Amont* vs *Livraisons UE & Prix `€/t`*.
   - **Enquête & Arbre CART** : arbre de décision SVG interactif (chemin actif surligné + badge `📍 MOIS ACTIF`), contribution en `%` des 4 capteurs, explications métier, checklist acheteur persistée et dépêches Google News cliquables.
   - **Sourcing Mondial (162)** : jauges de dépendance Chine + annuaire filtrable des alternatives hors Chine avec bouton `📍 Carte`.
   - **Validation & Méthode** : table des 6 crises historiques, audit *walk-forward* de l'arbre CART et export **Fiche d'Enquête PDF (1 page A4)**.

---

## 5. Utilisation de la pipeline Python (`sc_sentinel`)

```bash
cd sc_sentinel
pip install -r requirements.txt
# Sous PowerShell : $env:PYTHONPATH = "src"
# Sous Linux/macOS : export PYTHONPATH=src

# 1. Préparer les inventaires chinois & globaux
python -m sc_sentinel.cli prepare

# 2. (Optionnel, accès réseau) Actualiser les sources ouvertes gratuites
python -m sc_sentinel.cli fetch-energy --no-climate-trace
python -m sc_sentinel.cli fetch-eu-imports --start-year 2019
python -m sc_sentinel.cli fetch-satellite-poc --start-date 2020-01-01 --end-date 2026-11-30
python -m sc_sentinel.cli fetch-ports --start-year 2019
python -m sc_sentinel.cli fetch-news --start-year 2019 --end-year 2026

# 3. Exécuter le backtest, la fusion 4-sources et régénérer le site web
python -m sc_sentinel.cli backtest
python -m sc_sentinel.cli fuse
python -m sc_sentinel.cli build-webapp
```

### Exécuter les 27 tests unitaires
```bash
cd sc_sentinel
pytest tests/
```

---

## 6. Structure du dépôt

```text
Projet-Supply-Chain/
├── README.md                                        # Présentation complète du projet
├── critical_mineral_facilities.xlsx                 # Inventaire maître mondial (159 sites W/Mg/Dy)
├── sujet_projet_enpc_3a.pdf                         # Cahier des charges ENPC 3A
├── docs/
│   └── rapport_critique_architecture_sc_sentinel.md # Audit critique d'architecture & hygiène scientifique
└── sc_sentinel/
    ├── pyproject.toml                               # Métadonnées du package Python `sc_sentinel`
    ├── requirements.txt
    ├── AGENTS.md                                    # Règles d'hygiène scientifique & data
    ├── config/                                      # Configurations et inventaires CSV (W, Mg, Dy, POC CV)
    ├── src/sc_sentinel/
    │   ├── cli.py                                   # Interface ligne de commande unifiée
    │   ├── facilities.py                            # Normalisation sites, réseaux (SGCC/CSG) & collisions
    │   ├── sources/                                 # Connecteurs gratuits : ember, eurostat_comext, satellite_stac, portwatch, news_sensor, gacc_customs, climate_trace
    │   ├── analysis/                                # correlation, regime_backtest, iami (masque NDSI), fusion_engine (4 sources + Noisy-OR), decision_tree (CART walk-forward)
    │   └── webapp_builder.py                        # Générateur du bundle JSON/JS (162 sites × 94 mois)
    ├── tests/                                       # 27 tests unitaires (causalité, NDSI, Noisy-OR, NLP, CART)
    ├── data/                                        # Données réelles normalisées (Ember, Eurostat, IAMI, PortWatch, Google News)
    ├── reports/                                     # Briefings Markdown, séries fusionnées CSV, carte satellite HTML
    └── webapp/                                      # Site web interactif v3 (`index.html`, `sc_sentinel_data.js`, `lancer_site.bat`)
```

---

## 7. Limites assumées & pistes d'extension

1. **Trafic AIS PortWatch** : mesure le tonnage maritime total d'un port chinois (toutes marchandises), non isolé par métal ; il joue un rôle de capteur de congestion/blocage logistique régional.
2. **Agrégation douanière `HS6 280530`** : les douanes UE ne séparent pas le Dysprosium pur des autres métaux de terres rares à 6 chiffres ; les pics de prix unitaires incluent donc des effets de composition produit.
3. **Couverture satellitaire** : les sites chinois de terres rares lourdes du Sud (argiles ioniques du Jiangxi/Guangdong) nécessiteraient à terme un suivi radar **Sentinel-1 SAR** (insensible aux nuages de mousson) en complément de Sentinel-2 optique.
