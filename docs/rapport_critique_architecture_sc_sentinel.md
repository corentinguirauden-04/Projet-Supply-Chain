# Supply Chain Sentinel (ENPC 3A) — Audit Critique, Méthodologie Scientifique et Architecture Cible

Ce document constitue une revue critique approfondie de l'état d'avancement du projet **Supply Chain Sentinel** ([sujet_projet_enpc_3a.pdf](file:///c:/Users/coren/Documents/Projet-supply-chain/sujet_projet_enpc_3a.pdf)), de l'inventaire mondial des sites ([critical_mineral_facilities.xlsx](file:///c:/Users/coren/Documents/Projet-supply-chain/critical_mineral_facilities.xlsx)) et du prototype logiciel ([tungsten_energy_pipeline](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline)).

---

## 0. Synthèse critique de l'état actuel et Top 3 des expérimentations prioritaires

### 0.1. Diagnostic critique sans complaisance

Votre projet possède une **excellente fondation épistémologique** : les garde-fous posés dans [AGENTS.md](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/AGENTS.md) et la formalisation espace-état de la fiche ENPC ($Y_{i,t}^{(s)} = h_s(Z_{i,t}) + b_s + \varepsilon_{i,t}^{(s)}$) évitent les pièges classiques (confondre émissions et MWh, proximité et connexion réseau, corrélation et causalité).

Toutefois, en l'état actuel, **cinq verrous structurels et physiques empêchent le système de démontrer une capacité d'alerte précoce** :

1. **Incompatibilité mathématique entre fréquence mensuelle, latence de publication et cible d'anticipation (« 10 jours »)** : Le pipeline actuel fonctionne exclusivement au pas **mensuel** (`YYYY-MM-01`) avec des sources publiées entre $M+20$ et $M+45$ jours (Ember, Climate TRACE mensuel, douanes). Il faut impérativement séparer le **délai physique** $\Delta_{\text{phys}}$ (entre un arrêt d'usine en Chine et l'arrivée maritime en Europe : typiquement **45 à 90 jours**, incluant dédouanement et 30–40 jours de mer) du **délai informationnel net** :
   $$\Delta_{\text{net}} = \Delta_{\text{phys}} - \Delta_{\text{pub}}$$
   Avec une donnée mensuelle publiée à $t + 35\text{ jours}$, un système en temps réel découvre le choc alors que les conteneurs sont déjà en mer. Obtenir $\Delta_{\text{net}} \ge 10\text{ jours}$ de façon prouvable exige d'horodater la **date de disponibilité réelle** (`available_at`) de chaque observation et d'intégrer des capteurs à **haute fréquence** (journalier à hebdomadaire : thermique VIIRS Nightfire, Sentinel-5P TROPOMI, radar Sentinel-1, AIS/PortWatch, actualités GDELT).
2. **Erreur de ciblage douanier sur le tungstène (HS 2611)** : La documentation ([data_sources.md](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/docs/data_sources.md#L58)) cible les exportations chinoises **HS 2611** (minerais et concentrés de tungstène) comme proxy. **Or la Chine est importatrice nette massive de HS 2611** (depuis le Myanmar, la Russie, le Kazakhstan, le Rwanda et la Bolivie) et restreint fiscalement/administrativement l'exportation de concentré brut pour conserver le raffinage sur son territoire. Les flux chinois critiques pour l'Europe portent sur les **produits intermédiaires transformés** : **HS 28418010** (paratungstate d'ammonium – APT), **HS 28259012** (trioxyde $\text{WO}_3$), **HS 72028010** (ferrotungstène – FeW), **HS 81011000** (poudres de W) et **HS 28499020** (carbure de tungstène).
3. **Le paradoxe du rationnement électrique chinois (`限电` / *xiàndiàn*)** : Tester la corrélation entre la **production électrique totale provinciale** ([ember.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/ember.py#L106-L129)) et la production métallurgique échoue lors des épisodes les plus critiques. Lors de la canicule/sécheresse du bassin du Yangtsé en **août 2022** (Sichuan, Hunan, Jiangxi), la demande résidentielle de climatisation a bondi : la génération électrique totale peut rester haute (soutenue par le charbon) au moment exact où les autorités provinciales ordonnent l'arrêt des fonderies énergivores (`有序用电` / délestage industriel programmé). La bonne variable explicative n'est pas la génération brute, mais la **tension du système électrique** : déficit hydroélectrique désaisonnalisé combiné au choc de demande thermosensible (Degrés-Jours de Climatisation CDD).
4. **Asymétrie physique majeure entre vos 3 matières (Tungstène vs Magnésium vs Dysprosium)** : Commencer uniquement par le tungstène chinois cumule toutes les difficultés (hydrométallurgie APT sous bâtiment fermé à faible signature thermique spatiale, mines du Jiangxi largement **souterraines** sous couvert forestier subtropical nuageux à 70 % au printemps/été, absence de série mensuelle publique au NBS). À l'inverse, le **magnésium primaire au Shaanxi (procédé thermique Pidgeon à Fugu/Yulin, fours à 1 200 °C)** offre le **choc historique de référence absolu** pour l'Europe (fermeture administrative de ~35 fonderies sur 50 en septembre 2021 sous politique *Dual Control* $\rightarrow$ prix $\times 5$ de \$2 500/t à \$14 000/t et alerte de rupture de stocks automobiles européens dès octobre 2021).
5. **Collisions spatiales de centroïdes dans l'inventaire** : Les 159 sites de l'Excel sont tous géolocalisés au **centroïde de district ou de ville** (ex. 4 usines tungstène superposées exactement à `25.83, 114.93` au centre de Ganzhou ; 9 fonderies magnésium superposées sur 2 points à Fugu). Sans polygones d'emprise vérifiés, la Computer Vision lit du tissu urbain et l'analyse énergétique crée de la pseudo-réplication statistique.

> [!IMPORTANT]
> **Principe directeur recommandé pour réussir le projet ENPC 3A** : Ne cherchez pas à déployer d'emblée 159 sites avec des modèles profonds complexes. Construisez un **benchmark historique annoté et sans fuite temporelle** sur un **panel restreint de sites géo-vérifiés**, en comparant systématiquement des baselines physiques/statistiques interprétables aux modèles avancés, conformément aux critères d'évaluation de vos encadrants ([sujet_projet_enpc_3a.pdf](file:///c:/Users/coren/Documents/Projet-supply-chain/sujet_projet_enpc_3a.pdf)).

---

### 0.2. Les trois expérimentations les plus prometteuses à lancer en priorité

#### Expérimentation 1 — Backtest historique « Gold Standard » du canal Énergie $\rightarrow$ Métallurgie $\rightarrow$ Importations UE (2020–2026)
* **Hypothèse testée** : Un choc de contrainte électrique provinciale en Chine (rationnement *Dual Control* de sept.–nov. 2021 au Shaanxi/Hunan/Jiangxi ; sécheresse hydroélectrique d'août–sept. 2022 au bassin du Yangtsé) produit une anomalie détectable en amont qui précède la chute des exportations provinciales chinoises puis la baisse des importations mensuelles de l'UE-27.
* **Pourquoi croiser Magnésium (Shaanxi) et Tungstène APT/FeW (Jiangxi/Hunan/Fujian)** : Le magnésium de Fugu sert de **contrôle positif à très fort rapport signal/bruit** (choc énergétique pur, documenté, massif) permettant de calibrer et valider le détecteur avant d'évaluer sa sensibilité sur l'APT et le ferrotungstène (choc plus amorti par les stocks).
* **Données 100 % gratuites et immédiatement accessibles** :
  1. **Ember Subnational Monthly** (`Hydro`, `Coal`, `Total`) + **ERA5** (températures $\rightarrow$ CDD/HDD provinciaux).
  2. **Sentinel-5P TROPOMI** ($\text{SO}_2, \text{NO}_2$ hebdomadaire) + **VIIRS Nightfire (VNF)** (chaleur radiante nocturne sur le cluster de Fugu et les fonderies FeW).
  3. **Douanes chinoises GACC (`stats.customs.gov.cn`)** : exportations mensuelles **ventilées par province chinoise d'origine** pour HS8 `81041100` (Mg brut $\ge 99{,}8\%$), `28418010` (APT), `72028010` (FeW) et `28259012` ($\text{WO}_3$).
  4. **Eurostat Comext (`DS-045409`)** : importations mensuelles extra-UE27 en provenance de Chine aux codes CN8 correspondants.
* **Critère de succès falsifiable** : Détecter hors échantillon (entraînement/calibration pré-août 2021) la rupture de septembre 2021 et d'août 2022 avec un délai informationnel net $\Delta_{\text{net}} > 15\text{ jours}$ avant la matérialisation dans Eurostat Comext, et mesurer le taux de fausses alarmes sur 2019–2026.

#### Expérimentation 2 — POC Computer Vision multi-capteurs (Optique + Radar SAR + Thermique) sur 5 sites archétypaux géo-vérifiés
* **Hypothèse testée** : Un indicateur composite explicable (**IAMI**) combinant indices biophysiques intra-polygone et embeddings d'un modèle de fondation géospatial pré-entraîné (**Clay v1.5** ou **Prithvi-EO-2.0**) permet de suivre l'activité de surface sans ré-entraîner un réseau profond *from scratch*, à condition d'adapter le capteur à la physique du site.
* **Échantillon contrasté (5 sites avec vérité terrain ou événements datés)** :
  1. **Sandaozhuang (`USGS-W-MINE-01`, Henan)** : grande mine W/Mo à ciel ouvert en climat continental + production semestrielle exacte publiée par **CMOC (`603993.SS`)**.
  2. **Bayan Obo (Mongolie-Intérieure)** : mine géante REE à ciel ouvert en climat aride (faible ennuagement, fort contraste spectral).
  3. **Kuimeishan (`USGS-W-MINE-02`, Jiangxi) ou Nui Phao (`FAC-0053`, Vietnam)** : complexe tungstène en climat subtropical très nuageux $\rightarrow$ test décisif de l'apport de **Sentinel-1 SAR** et du suivi hydrologique des **bassins de résidus (*tailings ponds* via MNDWI)**.
  4. **Cluster de fonderies Pidgeon à Fugu (`FAC-0122` Guojiawan, Shaanxi)** : validation du signal thermique **Landsat LST / Sentinel-2 SWIR / VIIRS Nightfire** lors de l'arrêt de sept.–nov. 2021.
  5. **Témoin négatif urbain — Xiamen Tungsten Haicang (`FAC-0028`, Fujian)** : raffinerie hydrométallurgique d'APT sous hall industriel fermé $\rightarrow$ démontrer scientifiquement où Sentinel-2 optique atteint sa limite physique.
* **Polygones de référence** : Extraction directe depuis la base ouverte **Global Mining Polygons v2 de Maus et al. (2022, PANGAEA DOI `10.1594/PANGAEA.942325`)** + affinement manuel QGIS.

#### Expérimentation 3 — Prototype de corroboration Espace-État multi-sources (Amont + Événements + Ports Chine/UE)
* **Hypothèse testée** : Conformément au modèle latent du sujet ENPC ($Y_{i,t}^{(s)} = h_s(Z_{i,t}) + b_s + \varepsilon_{i,t}^{(s)}$), la corroboration entre au moins deux modalités indépendantes (ex. anomalie énergétique/thermique amont + signal d'événement presse/administratif GDELT + inflexion des escales vraquiers/conteneurs **IMF PortWatch** dans les ports d'exportation chinois identifiés via GACC) divise par plus de 2 le taux de faux positifs par rapport à chaque source prise isolément.
* **Identification préalable des vrais ports** : Au lieu de postuler Rotterdam *a priori*, extraire des données **GACC par district douanier chinois** (Xiamen, Guangzhou, Huangpu, Tianjin, Shanghai) et **Eurostat Comext par État membre déclarant** (Pays-Bas/Rotterdam, Belgique/Anvers, Allemagne/Hambourg) la répartition réelle des tonnages de W, Mg et terres rares.

---

## A. Audit détaillé de l'existant

### A.1. État réel d'avancement : Implémenté vs Préparé vs Idée

| Brique fonctionnelle | Statut réel | Fichiers concernés | Diagnostic technique |
|---|---|---|---|
| Consolidation inventaire W Chine (29 usines + 3 mines USGS) | **Opérationnel** | [facilities.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/facilities.py), [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L30-L52) | Fonctionnel, exporte CSV, GeoJSON et revue QA. Mais `coordinate_quality` ignore les sites déjà vérifiés. |
| Découverte centrales via GDB USGS (2023) | **Préparé (manuel)** | [usgs.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/usgs.py#L22-L82) | Le code lit une couche de centrales si le `.gdb` est téléchargé manuellement. **Aucune lecture des lignes HT ou sous-stations** n'est implémentée. |
| Découverte centrales via OpenStreetMap Overpass | **Implémenté (non relié à la suite)** | [osm.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/osm.py#L23-L70) | Requête `power~"^(plant\|generator)$"` fonctionnelle, mais **ses résultats ne sont jamais utilisés** par `fetch-energy` ni `analyze`. |
| Collecte Ember génération mensuelle provinciale | **Implémenté (fragilité schéma)** | [ember.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/ember.py#L29-L129) | Télécharge et normalise le CSV, mais **écrase la richesse du mix électrique** en n'analysant que le total provincial dans `analyze()`. |
| Collecte Climate TRACE v7 (actifs + émissions mensuelles) | **Implémenté (biais de troncature)** | [climate_trace.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/climate_trace.py#L15-L154) | Pagination `/v7/sources` et séries `/v7/sources/{id}` codées, mais filtre à 150 km sans frontière de réseau et tronque à 150 actifs globaux. |
| Série mensuelle de production/commerce Tungstène | **Coquille vide (bloquant)** | [tungsten.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/tungsten.py), [tungsten_production_monthly.csv](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/data/raw/tungsten/tungsten_production_monthly.csv) | Le fichier ne contient que l'en-tête CSV (0 ligne de données réelles). Aucun connecteur Comtrade/Eurostat/GACC n'est codé. |
| Analyse statistique énergie–tungstène | **MVP exploratoire limité** | [correlation.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L94-L171) | Pearson/Spearman retards 0–6 mois sur niveaux, MoM et YoY. Pas de désaisonnalisation lunaire, ni FDR, ni contrôle de variables omises. |
| Démo de bout en bout (`SYNTHETIC`) | **Opérationnel** | [demo.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/demo.py) | Génère 48 mois synthétiques avec rupture décalée de 2 mois ; bien étiqueté `SYNTHETIC`. |
| Dysprosium, Magnésium, CV Sentinel-2, Ports/AIS, Fusion | **Idée / Hors code** | Uniquement dans [critical_mineral_facilities.xlsx](file:///c:/Users/coren/Documents/Projet-supply-chain/critical_mineral_facilities.xlsx) | Aucune brique logicielle existante pour le moment. |

---

### A.2. Audit qualité de l'inventaire Excel (159 installations)

L'inspection complète des trois onglets (`Facilities`, `Summary`, `Methodology`) de [critical_mineral_facilities.xlsx](file:///c:/Users/coren/Documents/Projet-supply-chain/critical_mineral_facilities.xlsx) met en lumière quatre problèmes majeurs de qualité des données :

1. **Superposition exacte de coordonnées (centroïdes partagés)** : Sur les 29 sites tungstène chinois ([user_china_tungsten_facilities.csv](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/config/user_china_tungsten_facilities.csv)), plusieurs installations distinctes ont des coordonnées identiques au centième de degré :
   * **Ganzhou (`25.83, 114.93`)** : 4 sites empilés (`FAC-0010` Grand Sea, `FAC-0011` Huaxing, `FAC-0017` Jiangwu H.C. Starck, `FAC-0044` H.C. Starck Ganzhou — ces deux derniers désignant d'ailleurs possiblement la même co-entreprise sous deux sources différentes !).
   * **Chongyi (`25.68, 114.31`)** : 2 sites (`FAC-0006` Zhangyuan, `FAC-0023` Yaosheng).
   * **Shanghang (`25.05, 116.42`)** : 2 fonderies FeW (`FAC-0008` Ganmin, `FAC-0025` Shinwon).
   * **Haicang, Xiamen (`24.48, 117.98`)** : 2 entrées Xiamen Tungsten (`FAC-0027`, `FAC-0028`).
   * Le même phénomène affecte le **Dysprosium** (4 usines superposées à Longnan `24.91, 114.79` ; 3 à Mianning `28.55, 102.17`) et le **Magnésium** (6 fonderies superposées à Fugu `39.03, 111.07` et 3 à Xinmin `39.30, 110.97`).
2. **Confusion géochimique sur le Dysprosium chinois (35 sites)** : Les 35 sites chinois (`FAC-0057` à `FAC-0091`) proviennent tous de la liste administrative 2024 de China Rare Earth Group, avec la mention explicite `Dy-specific output NOT verified`. Or les usines du **Sichuan** (`FAC-0084` à `FAC-0089`, Mianning/Leshan) et de **Baotou** (`FAC-0090`) traitent principalement des minerais de **terres rares légères (bastnäsite : Ce, La, Pr, Nd)** dont la teneur en dysprosium est infime, tandis que la séparation industrielle du **dysprosium et du terbium (HREE)** est concentrée sur les argiles à adsorption ionique du **sud du Jiangxi (Longnan, Dingnan), Guangdong, Guangxi et Fujian** (alimentées aussi par les concentrés HREE importés du Myanmar). Garder les 35 sites sur un pied d'égalité diluerait tout signal spécifique au dysprosium.
3. **Hétérogénéité non typée des statuts opérationnels** : Le champ `status` est en texte libre et mélange des usines actives (`FAC-0042`, `FAC-0121`), des faillites (`FAC-0144` Ningxia Huiye), des arrêts temporaires ou définitifs (`FAC-0125`, `FAC-0150`, `FAC-0152` US Magnesium), des pilotes de laboratoire (`FAC-0099`, `FAC-0100`, `FAC-0104`) et des projets non construits (`FAC-0105`, `FAC-0106`, `FAC-0159`). Sans colonnes booléennes normalisées (`operational_status_enum`, `confidence_tier`, `is_duplicate_candidate`), un algorithme aval agrège des usines fantômes.
4. **Remarque sur l'essai Bayan Obo (Section 5.1)** : Comparer `10 octobre 2023`, `1er juin 2026` et `6 octobre 2026` illustre bien la dynamique de la fosse, mais mélange un écart pluriannuel (32 mois) et un fort contraste phénologique/solaire entre **juin** (solstice d'été, angle solaire haut, végétation steppique active) et **octobre** (automne sec, ombres rasantes dans la fosse profonde). Toute quantification automatique entre juin et octobre interprétera l'allongement des ombres de gradins comme une excavation nouvelle.

---

### A.3. Huit défauts d'architecture et bugs identifiés dans le code Python

L'audit ligne par ligne du code compilé dans [tungsten_energy_pipeline](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline) révèle huit problèmes concrets à corriger en priorité :

1. **Bug bloquant — `trade_proxy` silencieusement ignoré dans `analyze()`** : Dans [tungsten.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/tungsten.py#L7), `ALLOWED_LEVELS` autorise `"trade_proxy"` (recommandé par le README pour UN Comtrade). Mais dans [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L226-L247), seules les valeurs `"province"`, `"national"`, `"mine"` et `"facility"` sont routées vers `lagged_correlations()`. Une série douanière correctement étiquetée `trade_proxy` produit systématiquement `status = "no_comparable_series"`.
2. **Silo architectural entre `discover` et `fetch-energy`** : [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L55-L107) (`discover_power`) exporte `nearby_power_candidates.csv` (USGS + OSM à 100 km), mais [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L136-L168) (`fetch_energy`) ne lit jamais ce fichier et refait une recherche spatiale séparée à **150 km** sur Climate TRACE sans appariement d'entités (fuzzy matching nom/capacité/distance entre USGS, OSM et Climate TRACE).
3. **Erreur métier réseau électrique — Cercle euclidien de 150 km ignorant les frontières d'opérateurs de réseau** : Dans [climate_trace.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/climate_trace.py#L67-L98), les sites du sud du Jiangxi (`Dayu`, `Dingnan`, `Kuimeishan`) sont à moins de 40 km de la frontière du Guangdong. Un rayon de 150 km agrège des centrales du **Guangdong (China Southern Power Grid – CSG)** pour expliquer une mine du **Jiangxi (State Grid – SGCC)**, alors que la planification électrique et les ordres de délestage industriel sont strictement provinciaux et gérés par deux réseaux distincts.
4. **Bug de parsing potentiel et perte du mix énergétique dans `ember.py`** : Dans [ember.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/ember.py#L49-L64), si le fichier Ember est au format long (`Category`, `Subcategory`, `Variable`, `Unit`, `Value`), `_pick` associe `source_col` à `Subcategory` et filtre `Variable` sur `contains("generation")`, ce qui élimine `Coal` et `Hydro`. De plus, [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L223-L231) n'exploite que `ember_province_total_generation.csv`, jetant la série hydroélectrique pourtant causale dans les crises du sud de la Chine.
5. **Crash sur valeurs nulles (`np.inf`) et mélange de métriques dans `lagged_correlations()`** : Dans [correlation.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L124), `en_region` est agrégé par moyenne sur `date` sans grouper par `energy_metric` (passer `Coal` et `Hydro` dans la même table calculerait leur moyenne arithmétique sous un seul nom !). Et aux lignes [141-151](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L141-L151), si une centrale thermique tombe à `0` émission un mois donné (arrêt pour maintenance) puis redémarre, `pct_change()` génère `np.inf`, non filtré par `.dropna()`, provoquant une exception `ValueError` dans `scipy.stats.pearsonr`.
6. **Ruptures artificielles par panel non cylindré (Ember national & Climate TRACE)** :
   * Dans [climate_trace.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/climate_trace.py#L139-L140), `head(max_assets=150)` tronque globalement la liste des centrales sans quota minimal par site éloigné, et [correlation.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L38-L52) somme les émissions sans vérifier que le nombre d'actifs observés `nearby_asset_count` reste constant dans le temps.
   * Dans [correlation.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L70-L83), `national_energy_for_join` somme les provinces disponibles chaque mois sans contrôler que `province.nunique() == 31`.
7. **Violation de l'immuabilité de `data/raw/` et livrable manquant** : [pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L155) écrit la table normalisée `monthly` dans `data/raw/climate_trace/china_power_emissions_monthly.csv` (contraire à [AGENTS.md](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/AGENTS.md#L20)) et ne génère jamais `data/processed/climate_trace_nearby_emissions_monthly.csv` annoncé dans [README.md](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/README.md#L127).
8. **Absence d'horodatage de publication (`available_at`)** : Aucune table ne distingue la période mesurée (`observation_date = 2022-08-01`) de la date de mise à disposition publique (`available_at = 2022-09-22`). Or, sans cette double temporalité (*bitemporal modeling*), tout backtest d'Early Warning souffre de **fuite d'information temporelle (*look-ahead bias*)**.

---

## B. Approfondissement de la piste Énergie – Tungstène

### B.1. Chaîne métallurgique et sensibilité énergétique différenciée

Il est indispensable de modéliser séparément les quatre maillons physiques du tungstène, car leur intensité électrique et leur vulnérabilité aux délestages diffèrent d'un facteur 5 :

```mermaid
flowchart LR
    M["1. Mine (Souterraine ou Ciel ouvert)<br/>Minerai 0.2-0.5% WO3"] --> C["2. Concentrateur (Concassage / Flottation)<br/>Concentré 65% WO3 (HS 2611)"]
    C --> R["3a. Hydrométallurgie alcaline + vapeur<br/>APT 88.5% WO3 (HS 28418010)"]
    C --> F["3b. Four à arc électrique submergé<br/>Ferrotungstène FeW (HS 72028010)"]
    R --> P["4. Calcination / Réduction H2 / Carburation<br/>WO3 (HS 28259012), Poudre W (HS 81011000), WC"]
```

* **Mines et concentrateurs (`WO3_concentrate`)** : Sensibles aux **pluies extrêmes / inondations** (Jiangxi/Hunan mai–juillet), aux **campagnes d'inspection de sécurité minière** et aux **quotas semestriels d'extraction du MNR (`开采总量控制指标`)**. Intensité électrique modérée par tonne d'usine, mais arrêt brutal en cas de coupure réseau rurale.
* **Raffineries d'APT (`APT`)** : Procédé hydrométallurgique (attaque soude caustique à chaud en autoclave, échange d'ions, cristallisation). Dépend autant de la **vapeur industrielle (charbon/gaz)** et des **inspections environnementales** (effluents ammoniacaux, résidus arséniés) que de l'électricité (~1 500–3 000 kWh/t).
* **Fonderies de Ferrotungstène (`FeW`)** : Électrométallurgie lourde (~4 000–5 500 kWh/t). **Cible prioritaire n°1 des arrêtés provinciaux de délestage électrique (`有序用电`)**, au même titre que le magnésium Pidgeon et les ferroalliages.

### B.2. Stratégie de données vérifiées pour lever chaque verrou

1. **Centrales proches et centrales captives industrielles (`自备电厂`)** :
   * Intégrer **Global Energy Monitor — Global Integrated Power Tracker (GIPT) / Global Coal Plant Tracker (GCPT)** (`https://globalenergymonitor.org/download-data/`, licence **CC BY 4.0**, gratuit). Contrairement au GDB USGS figé en 2023 ou à OSM incomplet en Chine intérieure, GEM fournit des coordonnées exactes vérifiées par satellite, le statut unitaire actualisé semestriellement, le propriétaire et surtout l'attribut **Captive Power Plant** (indiquant si une centrale thermique alimente directement un complexe métallurgique ou chimique !).
   * Restreindre l'appariement spatial **à l'intérieur de la même province / du même opérateur réseau (SGCC vs CSG)** et pondérer les émissions **Climate TRACE** par l'inverse de la distance bornée ou la capacité installée, sur un **panel cylindré d'actifs** (actifs présents sur 100 % de la fenêtre temporelle).
2. **Disponibilité électrique industrielle provinciale et restrictions (`限电`)** :
   * Construire à partir d'**Ember China Monthly** + **ERA5 (Copernicus Climate Data Store)** deux indicateurs structurels explicables :
     * **Anomalie d'offre hydroélectrique provinciale** : $Z_{\text{hydro}, p, t}$ (résidu STL de la génération `Hydro` en TWh au Hunan, Jiangxi, Fujian, Yunnan, Guangxi, Sichuan).
     * **Indice de tension électrique industrielle (*Grid Stress Proxy*)** : interaction entre déficit hydroélectrique et excès de demande résidentielle de climatisation/chauffage mesuré par les anomalies de **Cooling/Heating Degree Days ($\Delta\text{CDD}_{p,t}, \Delta\text{HDD}_{p,t}$)**.
   * Capturer directement les **ordres administratifs de rationnement** via l'API ouverte **GDELT DOC 2.0** (requêtes historiques gratuites depuis 2017 sur la presse économique et énergétique chinoise : `限电`, `有序用电`, `错峰生产`, `停产`, croisés avec les provinces et filières `钨`, `镁`, `稀土`).
3. **Consommation énergétique réelle des sites** :
   * Exploiter les **rapports annuels et ESG officiels** (portail public **CNINFO** / bourses de Shanghai et Shenzhen) des cinq géants cotés présents dans votre inventaire : **CMOC (`603993.SS`)** pour la mine de Sandaozhuang (`USGS-W-MINE-01`), **Xiamen Tungsten (`600549.SS`)** pour Haicang/Longyan (`FAC-0009`, `FAC-0027`, `FAC-0028`), **China Tungsten & Hightech (`000657.SZ`)** pour Shizhuyuan (`FAC-0016`), **Chongyi Zhangyuan Tungsten (`002378.SZ`)** pour `FAC-0006`, et **Guangdong Xianglu Tungsten (`002842.SZ`)** pour `FAC-0013` et `FAC-0020`. Ces rapports donnent des ancres annuelles/semestrielles vérifiées de production (tonnes) et de consommation électrique (MWh) pour calibrer les ordres de grandeur.
   * Solliciter en parallèle un accès recherche universitaire ENPC auprès de **IPE Blue Map (`ipe.org.cn`)** pour les relevés horaires/journaliers de cheminées industrielles (**CEMS** : $\text{SO}_2, \text{NO}_x$, débits de fumées des fonderies).
4. **Débloquer immédiatement la variable Tungstène (sans attendre d'abonnement payant)** :
   * Le **NBS (`stats.gov.cn`)** ne publie pas de série mensuelle publique pour le concentré de tungstène.
   * **Solution gratuite immédiate (Niveau Provincial !)** : Requêter la plateforme officielle des **Douanes chinoises GACC (`https://stats.customs.gov.cn/`)** en cochant le regroupement par **lieu d'enregistrement de l'expéditeur (`收发货人注册地` = province chinoise)** et **affichage mensuel (`分月展示`)** sur les codes HS8 séparés :
     * `28418010` : Paratungstate d'ammonium (APT) — exportations mensuelles du Jiangxi, Hunan, Fujian, Xiamen.
     * `72028010` : Ferrotungstène — exportations mensuelles.
     * `28259012` / `81011000` : Oxydes et poudres de tungstène.
     * `26110000` : Minerais et concentrés de tungstène — à suivre côté **importations chinoises** (indicateur de tension sur l'offre minière domestique !).
   * **Cible aval européenne directe (Gratuit via API REST)** : **Eurostat Comext (`DS-045409`)** fournit gratuitement par API SDMX/JSON-stat les importations mensuelles de l'UE-27 depuis la Chine en quantité (tonnes) et valeur (€) aux codes CN8 `28418000` (tungstates/APT), `72028000` (FeW), `81011000` (poudres W), `81041100` (magnésium brut) et `284690...` (composés de terres rares lourdes).
   * **Option payante ciblée (si budget Chaire disponible)** : Un export CSV historique académique unique chez **FerroAlloyNet** ou **SMM (Shanghai Metals Market)** ciblé sur deux séries mensuelles : *China Monthly APT Output by Province* et *China APT/FeW Smelter Operating Rate (%)*.

---

### B.3. Méthodologie statistique et économétrique rigoureuse

> [!WARNING]
> **Pourquoi les corrélations simples de `correlation.py` produisent des faux positifs** : En Chine, (1) le **Nouvel An Lunaire** déplace une chute de 20–40 % d'activité industrielle et électrique entre janvier et février d'une année à l'autre, faussant à la fois les variations mensuelles (MoM) et les glissements annuels calendaires (YoY) ; (2) un ralentissement macroéconomique réduit **simultanément** la demande d'électricité et la production métallurgique sans aucune causalité énergétique.

Voici le protocole économétrique en quatre niveaux à implémenter pour tester rigoureusement l'hypothèse :

1. **Prétraitement calendaire chinois et stationnarisation** :
   * Pour les séries mensuelles, neutraliser l'effet mobile du Nouvel An Chinois soit en incluant une variable explicite du **nombre de jours ouvrés hors congés légaux chinois** par mois (package Python `chinese-calendar`), soit par désaisonnalisation **STL robuste avec régresseur de fête mobile** (ou agrégation bimestrielle Janvier–Février en contrôle de robustesse).
2. **Baseline corrigée : Corrélations croisées sur résidus pré-blanchis (*Pre-whitened CCF*) + FDR** :
   * Ajuster un modèle $\text{SARIMA}$ sur la série énergétique $X_t$ pour extraire l'innovation blanche $\hat{u}_t$, filtrer $Y_t$ avec le même opérateur autorégressif pour obtenir $\hat{v}_t$, puis calculer la CCF entre $\hat{u}_t$ et $\hat{v}_{t+k}$ ($k \in \{0, \dots, 6\}$).
   * Appliquer systématiquement la correction du **False Discovery Rate de Benjamini-Hochberg** (`statsmodels.stats.multitest.multipletests(pvals, method="fdr_bh")`) sur l'ensemble de la grille (provinces $\times$ produits $\times$ retards).
3. **Modèle d'inférence principal : Projections Locales en Panel de Jordà (2005) avec effets fixes bidimensionnels** :
   Avec un historique de $T \approx 60\text{ à }100$ mois et $N \approx 5\text{ à }7$ provinces productrices, un VAR multivarié perd trop de degrés de liberté. Les **Projections Locales en panel** estiment directement la réponse impulsionnelle cumulée à chaque horizon $h \in \{0, 1, \dots, 6\}$ :
   $$\Delta_h y_{p, t+h} = \alpha_p^{(h)} + \tau_t^{(h)} + \beta^{(h)} S_{p,t}^{\text{energy}} + \sum_{\ell=1}^{2} \rho_\ell^{(h)} \Delta y_{p, t-\ell} + \boldsymbol{\gamma}^{(h)\top} \mathbf{W}_{p,t} + \varepsilon_{p, t+h}$$
   où :
   * $\Delta_h y_{p, t+h} = \ln Y_{p, t+h} - \ln Y_{p, t-1}$ est la variation cumulée de l'activité/exportation de la matière dans la province $p$.
   * $\alpha_p^{(h)}$ (**effet fixe province**) élimine les différences structurelles de taille entre Jiangxi et Yunnan.
   * $\tau_t^{(h)}$ (**effet fixe temps**) **absorbe automatiquement tous les chocs macroéconomiques mondiaux, les prix internationaux, le PMI manufacturier chinois et le calendrier lunaire communs à toutes les provinces !** L'identification repose alors proprement sur la **variation différentielle inter-provinciale** (ex. le Hunan/Jiangxi subit une sécheresse hydroélectrique au mois $t$ alors que le Henan thermique n'en subit pas).
   * $\mathbf{W}_{p,t}$ inclut les quotas provinciaux MNR et la pluviométrie extrême (inondations minières).
   * Les erreurs standards sont estimées par **Driscoll-Kraay** (`linearmodels.panel.PanelOLS`), robustes à l'autocorrélation et à la dépendance spatiale inter-provinces.
4. **Identification Choc d'Offre vs Choc de Demande par restriction de signes Prix–Quantité** :
   * Un véritable choc de rationnement électrique est un **choc d'offre négatif** : la quantité produite/exportée baisse ($\Delta Q < 0$) **tandis que le prix spot domestique de l'APT/FeW ou son spread par rapport à Rotterdam augmente** ($\Delta P > 0$). À l'inverse, une baisse de demande industrielle entraîne $\Delta Q < 0$ et $\Delta P \le 0$. Croiser le signal énergétique avec le signe de $\Delta P_t$ élimine la majeure partie des faux positifs conjoncturels.

---

## C. Développement de l'indicateur industriel par Computer Vision (IAMI)

### C.1. Ce qui est réellement observable par satellite selon le type d'installation

Toutes les installations de votre inventaire ne sont pas égales devant les lois de l'optique et de la thermodynamique :

| Type d'installation | Exemples dans votre inventaire | Sentinel-2 Optique (10–20 m) | Sentinel-1 SAR (10 m, tout-temps) | Thermique & Gaz (VIIRS VNF, Landsat LST, TROPOMI) | Verdict de faisabilité CV |
|---|---|---|---|---|---|
| **Mine à ciel ouvert** | Sandaozhuang (W/Mo), Bayan Obo (REE), Nui Phao (W) | Extension de fosse, pistes, stocks minerai (BSI), eau/boues fraîches du bassin de résidus (MNDWI) | Décohérence InSAR $\gamma$ sur fronts de taille actifs ; rugosité des haldes | Faible (hors poussières) | **Élevée (P0)** — Signal spatial direct et fort |
| **Mine souterraine + Concentrateur** | Kuimeishan (W), Dangping (W), Panasqueira (W), Sangdong (W) | **Fosse invisible** ; suivre la turbidité/surface d'eau active du **bassin à résidus** et l'aire de stockage ROM | Rétrodiffusion/décohérence sur verse à stériles et parc à minerai malgré nuages (Jiangxi !) | Non pertinent | **Moyenne (P1)** — Uniquement via bassins de décantation et stocks extérieurs |
| **Fonderie pyrométallurgique (> 1 000 °C)** | Fonderies FeW (`FAC-0008`, `FAC-0012`), Fonderies Mg Pidgeon à Fugu (`FAC-0120`–`0137`) | Toitures invariantes ; anomalies radiatives **SWIR (B11/B12)** sur foyers intenses et stocks de charbon/laitier | Rotation de grands tas extérieurs de charbon/ferrosilicium/dolomie | **Très fort** : **VIIRS Nightfire** (quotidien nocturne), **Landsat 8/9 LST** (100 m), **TROPOMI $\text{SO}_2/\text{NO}_2$** | **Élevée en Thermique/Gaz (P0)** — Faible en RGB pur |
| **Usine hydrométallurgique / Séparation chimique (< 250 °C)** | 23 raffineries APT Chine, 35 usines séparation Dy/REE, Solvay La Rochelle | Bâtiments fermés invariants ; seuls les bassins d'effluents/évaporation et parkings poids lourds (> 10 m bruité) bougent | Très faible | Quasi nul en SWIR ; léger $\Delta\text{LST}$ sur tours de refroidissement de très grands complexes | **Faible en satellite gratuit (P2)** — Privilégier énergie/CEMS/douanes |
| **Terminaux portuaires (Vrac / Conteneurs)** | Xiamen, Guangzhou, Tianjin, Rotterdam, Anvers, Hambourg | Taux d'occupation des parcs à conteneurs / stocks de vrac ; navires à quai | Détection métallique forte (conteneurs empilés, grues, navires à quai sous nuages !) | Non pertinent | **Moyenne en CV (P2)** — Mais **AIS / PortWatch est supérieur** pour le flux |

> [!TIP]
> **Idée clé en télédétection minière** : Sur une mine souterraine dotée d'une usine de concentration sur site (cas fréquent au Jiangxi et au Portugal à Panasqueira), le front d'abattage est sous terre, mais **chaque tonne de minerai broyée et flottée génère ~0,99 tonne de rejets humides (*tailings*) envoyés au bassin de décantation** ! Suivre l'indice d'humidité/turbidité **MNDWI** et la fraction de boue fraîche sur le polygone du bassin de résidus est souvent un bien meilleur proxy d'activité mensuelle que la superficie totale de la fosse (qui évolue par paliers pluriannuels).

---

### C.2. Architecture CV recommandée : Modèles de fondation géospatiaux vs entraînement spécifique

**Faut-il entraîner un U-Net ou SegFormer *from scratch* ? Non.** Avec 3 à 30 mines annotées, un modèle de segmentation supervisé classique sur-apprend la réflectance locale du sol et confond ombres topographiques, eau saisonnière et excavations.

Nous recommandons une **architecture hybride à deux étages** (alliant explicabilité physique et modèles de fondation pré-entraînés) :

1. **Étage 1 — Zonage sémantique semi-automatique de référence (1 fois par an par site)** :
   * Récupérer les polygones d'emprise minière existants dans **Maus et al. (2022) (`PANGAEA.942325`)**.
   * Subdiviser dans QGIS (ou avec l'aide interactive de **SAM 2 via `samgeo`** sur composite Sentinel-2 sans nuages) chaque site en **4 sous-polygones fonctionnels fixes** : (a) `active_pit` (fosse), (b) `tailings_pond` (bassin de résidus), (c) `stockpile_waste` (stocks de minerai / stériles), (d) `plant_buildings` + un anneau témoin rural `background_buffer` (2 à 5 km autour du site pour normaliser la météo et la phénologie !).
2. **Étage 2 — Extraction automatique de séries temporelles biophysiques et d'embeddings pré-entraînés (tous les 5–12 jours)** :
   * **Voie A — Indices spectraux et radar interprétables (Baseline obligatoire)** :
     * Sur `tailings_pond` : fraction de surface en eau/pulpe active ($\text{MNDWI} = \frac{B03 - B11}{B03 + B11} > 0$) et ratio de turbidité ($B04 / B03$).
     * Sur `active_pit` + `stockpile_waste` : **Bare Soil Index** ($\text{BSI}$) et **variance temporelle de rétrodiffusion Sentinel-1 SAR** ($\text{Var}_{30\text{j}}(\sigma^0_{\text{VH}})$) ou perte de cohérence $\gamma$ — qui mesure physiquement le remaniement mécanique des surfaces même sous la mousson du Jiangxi !
     * Sur `plant_buildings` (fonderies FeW / Mg) : **anomalie thermique différentielle Landsat 8/9 LST** ($\Delta T_{i,t} = \text{P95}(T_{\text{plant}, t}) - \text{Med}(T_{\text{background\_buffer}, t})$) + flux **VIIRS Nightfire**.
   * **Voie B — Change Detection par Modèle de Fondation Géospatial (SOTA sans sur-apprentissage)** :
     * Utiliser **Clay v1.5** (pré-entraîné nativement sur Sentinel-2 multispectral **et** Sentinel-1 SAR) ou **Prithvi-EO-2.0 (NASA/IBM)** via `TorchGeo` en extracteur de caractéristiques gelé (*frozen backbone*).
     * Calculer la **carte de distance cosinus dense** entre les patch-embeddings de la date $t$ et la médiane des embeddings du **même trimestre des années précédentes** (comparaison désaisonnalisée à angle solaire comparable !), filtrée hors masques nuages/ombres. Pour affiner les contours de nouvelles excavations, un décodeur léger type **ChangeFormer** pré-entraîné sur *LEVIR-CD / S2Looking* peut être testé en comparaison.

---

### C.3. Définition mathématique des trois sorties de l'IAMI

Pour chaque installation $i$ de classe physique $c$ à la date $t$, le système produit le triplet explicable $(\text{IAMI}_{i,t}, A_{i,t}, C_{i,t})$ :

1. **`Activity Index` ($\text{IAMI}_{i,t} \in [0, 100]$)** :
   Chaque variable physique brute $x_{i,k,t}$ ($k \in \{\text{bassin\_MNDWI}, \text{remaniement\_SAR}, \text{changement\_GFM}, \Delta\text{LST}\}$) est transformée sur l'historique passé du site $\mathcal{H}_{<t}(i)$ par sa fonction de répartition empirique régularisée $F_{i,k}(x_{i,k,t}) \in [0, 1]$ (garantissant zéro fuite du futur), puis agrégée avec des poids métier fixes $w_k^{(c)}$ ($\sum_k w_k^{(c)} = 1$) propres à la classe d'installation $c$ :
   $$\text{IAMI}_{i,t} = 100 \sum_{k=1}^{K_c} w_k^{(c)} F_{i,k}(x_{i,k,t})$$
   Une valeur de $50$ correspond au régime médian historique propre au site $i$.
2. **`Activity Anomaly Score` ($A_{i,t} \in \mathbb{R}$)** :
   Z-score robuste calculé sur l'écart au profil saisonnier historique $\mathcal{S}(t)$ (même mois/trimestre sur les années passées) :
   $$A_{i,t} = \frac{\text{IAMI}_{i,t} - \text{Med}\big(\text{IAMI}_{i, \mathcal{S}(t)}\big)}{1{,}4826 \cdot \text{MAD}\big(\text{IAMI}_{i, \mathcal{S}(t)}\big) + \epsilon}$$
   Un score $A_{i,t} \le -2{,}5$ signale un ralentissement ou arrêt inhabituel ; $A_{i,t} \ge +2{,}5$ signale une expansion ou suractivité atypique.
3. **`Data Confidence` ($C_{i,t} \in [0, 1]$)** :
   Score multiplicatif auditant objectivement la qualité de l'observation :
   $$C_{i,t} = \mathbb{I}_{\text{footprint\_verified}}(i) \cdot (1 - f_{\text{SCL\_masked}, i,t})^{1{,}5} \cdot \exp\!\left(-\frac{\Delta t_{\text{days}, i,t}}{30}\right) \cdot \left(0{,}6 + 0{,}4 \, \mathbb{I}_{\text{multi\_sensor}}(i,t)\right)$$
   * **Garde-fou critique** : Tant qu'un site n'a pas son polygone vérifié ($\mathbb{I}_{\text{footprint\_verified}}(i) = 0$, cas actuel des 29 centroïdes de l'Excel), $C_{i,t} = 0$ par construction et le moteur d'alerte s'interdit d'émettre un signal satellite sur ce site.
   * $f_{\text{SCL\_masked}, i,t}$ est la proportion exacte du polygone couverte par les classes invalides de la bande **SCL** de Sentinel-2 L2A (`3: Cloud Shadows`, `8: Cloud medium prob`, `9: Cloud high prob`, `10: Thin cirrus`, `1: Saturated`).

---

## D. Catalogue critique et priorisation des sources vérifiées

Toutes les sources ci-dessous existent réellement et leurs conditions d'accès ont été vérifiées :

| Priorité | Source | Niveau / Usage | Accès & Coût | Granularité spatiale | Fréquence & Latence pub. | Historique | Fiabilité & Limites critiques |
|---|---|---|---|---|---|---|---|
| **P0** | **Ember China Electricity Data** | Offre électrique provinciale par source (`Coal`, `Hydro`, `Total`) | **Gratuit** (CSV direct, CC BY 4.0) | 31 provinces chinoises | Mensuelle (~$M+25\text{ j}$) | Janv. 2016 – présent | Haute. Modélise le solaire distribué et désagrège le thermique NBS via GEM. Ne mesure pas la livraison à l'usine. |
| **P0** | **ERA5 Reanalysis (Copernicus CDS)** | Calcul des CDD/HDD et anomalies de précipitations (sécheresse/inondation) | **Gratuit** (API `cdsapi`, licence Copernicus) | Grille $0{,}25^\circ$ (~28 km) ou province | Horaire / Journalière (~$J+5$) | 1940 – présent | Très haute. Indispensable pour séparer pic de climatisation résidentielle et disponibilité industrielle. |
| **P0** | **Global Energy Monitor (GIPT / GCPT)** | Géolocalisation exacte centrales, capacités MW, statut, **centrales captives** | **Gratuit** (Excel/GIS sur `globalenergymonitor.org`, CC BY 4.0) | Unité / Centrale exacte | Semestrielle | Historique complet | Très haute sur charbon/gaz/hydro > 20–30 MW. Bien plus à jour et précis que USGS 2023 ou OSM en Chine. |
| **P0** | **Douanes Chinoises GACC (`stats.customs.gov.cn`)** | Exports mensuels **par province chinoise** et **par port/douane** (HS8 `28418010` APT, `72028010` FeW, `81041100` Mg) | **Gratuit** (Portail interactif officiel) | Province chinoise / District douanier | Mensuelle (~$M+20\text{ j}$) | 2015 – présent | Très haute (officielle). C'est un flux commercial (influencé par stocks/quotas/licences d'export), pas la production minière brute. |
| **P0** | **Eurostat Comext (`DS-045409`)** | **Variable cible aval** : importations mensuelles UE-27 CN8 par pays partenaire et État membre | **Gratuit** (API REST SDMX/JSON-stat sans clé) | Pays UE déclarant $\times$ Pays origine | Mensuelle (~$M+45\text{ j}$) | 1988 – présent | Très haute. Mesure directement la matérialisation d'une baisse d'approvisionnement en Europe. |
| **P0** | **Maus et al. (2022) Global Mining Polygons v2** | Polygones d'emprise exacts de 44 929 sites miniers mondiaux sur Sentinel-2 | **Gratuit** (`doi.org/10.1594/PANGAEA.942325`, GeoPackage CC BY) | Polygone exact du site (10 m) | Statique de référence | Baseline 2000–2022 | Haute. Accélère radicalement la validation géométrique des mines ouvertes et bassins de résidus. |
| **P0** | **Copernicus Data Space (Sentinel-2 L2A & Sentinel-1 GRD/SLC)** | Imagerie optique 10–20 m + radar SAR tout-temps 10 m sur mines, bassins et ports | **Gratuit** (API STAC / OData / openEO) | Pixel 10 m / 20 m | Revisite 5 j (S2) et 6–12 j (S1) ; latence < 24 h | 2015 (S2) / 2014 (S1) – présent | Très haute. S1 est indispensable au Jiangxi/Hunan (65–80 % de nuages au printemps/été). |
| **P1** | **VIIRS Nightfire (VNF — EOG Mines) & Sentinel-5P TROPOMI** | Détection thermique nocturne des fours (> 800 °C) et panaches $\text{SO}_2/\text{NO}_2$ des fonderies | **Gratuit** (Copernicus STAC pour S5P ; archives ouvertes/académiques EOG pour VNF) | ~750 m (VNF) ; $3{,}5 \times 5{,}5\text{ km}$ (TROPOMI) | **Journalière** (latence 1–3 j pour S5P NRT/OFFL) | 2012 (VNF) / 2018 (S5P) – présent | Excellente sur fonderies Mg (Fugu), FeW et complexes métallurgiques (Baotou). |
| **P1** | **Climate TRACE API v7** | Émissions mensuelles estimées par actif individuel (`power`, `mineral-extraction`, `manufacturing`) | **Gratuit** (API publique beta) | Actif géolocalisé | Mensuelle (~$M+45\text{ à }60\text{ j}$) | Janv. 2021 – présent | Moyenne (modèle d'estimation hybride IA/satellite, pas un compteur physique ; latence importante). |
| **P1** | **IMF PortWatch (ArcGIS REST API)** | Escales journalières et volumes estimés (tirant d'eau) sur 2 065 ports et 28 détroits | **Gratuit** (API publique sans clé, rafraîchie chaque mardi) | Polygone portuaire | **Journalière** (rafraîchie hebdo à $J+4\text{ à }7$) | Janv. 2019 – présent | Haute pour la congestion macro-portuaire ; ne distingue pas le métal contenu dans un porte-conteneurs. |
| **P1** | **GDELT Project 2.0 + Communiqués MNR / Sociétés cotées (`603993`, `600549`, `000657`, `002378`)** | Détection temps réel d'arrêtés de rationnement électrique (`限电`), quotas miniers, incidents et vérité terrain semestrielle | **Gratuit** (API GDELT / BigQuery ; rapports publics CNINFO) | Ville / Province / Entreprise | **15 min (GDELT)** ; Semestrielle (rapports financiers) | 2015 – présent | Haute pour dater exactement les chocs réglementaires et valider les volumes/MWh réels des majors. |
| **P1** | **Landsat 8/9 Collection 2 Level-2 Surface Temperature** | Anomalies thermiques de surface $\Delta\text{LST}$ autour des fonderies et grands complexes chimiques | **Gratuit** (USGS / Microsoft Planetary Computer STAC) | 100 m natif (rééchantillonné 30 m) | Revisite 8 jours (L8+L9 combinés), hors nuages | 2013 – présent | Bonne sur grands complexes (> $300 \times 300\text{ m}$), sensible aux nuages. |
| **P2** | **UN Comtrade API v1** | Commerce international harmonisé HS6 (`2611`, `284180`, `720280`, `810411`) | **Freemium** (Clé gratuite limitée à 500 req/jour ; bulk payant) | Pays uniquement (pas de province) | Mensuelle (~$M+45\text{ à }90\text{ j}$) | 1988 – présent | Utile pour pays tiers (Vietnam, Russie, Autriche), mais moins précis que GACC (Chine) et Eurostat Comext (UE). |
| **P2** | **AISStream (`aisstream.io`)** | Flux WebSocket AIS brut temps réel | **Gratuit** (Clé API GitHub) | Position navire GPS | **Temps réel** (flux continu, **zéro archive historique !**) | Temps réel seul | Couverture côtière terrestre inégale en Asie (pas d'AIS satellitaire complet gratuit) et impossible de backtester le passé sans historiser soi-même. |
| **P2** | **FerroAlloyNet / SMM / Asian Metal** | Production physique mensuelle d'APT, concentré $\text{WO}_3$, stocks d'usines et taux d'utilisation (%) | **Payant** (Abonnement commercial ~$2 000–$8 000/an ; négocier extrait académique) | Province chinoise / Échantillon d'usines | Mensuelle / Hebdomadaire (prix/taux d'op.) | ~2015 – présent | Référence métier absolue sur le tungstène et le magnésium chinois, mais coût commercial à arbitrer avec la Chaire. |

---

## E. Feuille de route progressive en 8 étapes

```mermaid
flowchart TD
    S1["1. Validation & Taxonomie Inventaire (Sem. 1-2)"] --> S2["2. Géolocalisation Exacte & Graphe Électrique (Sem. 2-3)"]
    S2 --> S3["3. Collecte & Historisation Énergie / Météo (Sem. 3-4)"]
    S2 --> S4["4. Collecte Séries Métaux, Douanes & Prix (Sem. 3-4)"]
    S3 --> S5["5. Modèles Économétriques & Backtest 2021-2022 (Sem. 5-6)"]
    S4 --> S5
    S2 --> S6["6. POC Computer Vision Mines & Bassins (Sem. 5-7)"]
    S6 --> S7["7. Extension Thermique Fonderies & Ports PortWatch (Sem. 7-9)"]
    S5 --> S8["8. Fusion Espace-État & Early Warning Explicable (Sem. 9-11)"]
    S7 --> S8
```

### Étape 1 — Validation et enrichissement de l'inventaire des sites
* **Données** : [critical_mineral_facilities.xlsx](file:///c:/Users/coren/Documents/Projet-supply-chain/critical_mineral_facilities.xlsx), rapports USGS OFR 2026-1018, rapports annuels CNINFO/Lynas/Masan, liste HREE Jiangxi/Guangdong.
* **Traitements** : Dédupliquer les co-entreprises co-localisées (ex. `FAC-0017` vs `FAC-0044`), normaliser le statut en énumération stricte (`operating`, `curtailed`, `idle`, `under_construction`, `closed`, `unverified`), ajouter `process_route` (`open_pit_mine`, `underground_mine_concentrator`, `hydromet_apt`, `submerged_arc_few`, `pidgeon_mg`, `ion_adsorption_hree_sep`) et `grid_operator` (`SGCC`, `CSG`, `other`). Filtrer les 35 sites Dy chinois pour isoler les ~15 véritables séparateurs HREE (Jiangxi/Guangdong/Guangxi/Fujian).
* **Bibliothèques Python** : `pandas`, `openpyxl`, `pydantic` / `pandera` (validation stricte du schéma).
* **Livrables** : `data/processed/facilities_master_v2.parquet` (+ export `.csv`) et rapport de couverture/qualité par matière.
* **Difficultés & Validation** : Ambiguïté des noms anglais traduits du chinois $\rightarrow$ **ajouter une colonne `chinese_name` (`中文名称`)** pour chaque site chinois ! Sans le nom en sinogrammes (ex. `崇义章源钨业股份有限公司`), il est impossible de retrouver l'adresse industrielle exacte ou les permis environnementaux. Critère : 100 % des sites du sous-échantillon pilote (15–20 sites) dotés d'un nom chinois, d'un statut vérifié et d'une filière métallurgique typée.

### Étape 2 — Géolocalisation exacte (polygones) et graphe spatial énergétique
* **Données** : Polygones **Maus et al. (2022)** (`PANGAEA.942325`), **Global Energy Monitor (GIPT/GCPT)**, geodatabase **USGS China GIS 2023** (centrales + **lignes HT** + sous-stations), OSM Overpass, tuiles satellite haute résolution dans QGIS.
* **Traitements** : Croisement spatial des mines avec Maus et al. ; digitalisation manuelle dans QGIS des polygones d'emprise (`footprint.geojson`) pour les 15–20 sites prioritaires ; appariement multi-sources des centrales (GEM $\leftrightarrow$ USGS $\leftrightarrow$ Climate TRACE par distance $< 3\text{ km}$ + similarité de nom/capacité) ; filtrage des relations site–centrale **à l'intérieur de la même province/réseau** ; calcul de distance au poste/ligne HT le plus proche.
* **Bibliothèques Python** : `geopandas`, `pyogrio`, `shapely>=2.0`, `rapidfuzz` (déduplication noms de centrales).
* **Livrables** : `site_footprints_verified.geojson`, `power_plants_reconciled.parquet`, `site_grid_topology_links.geojson`.
* **Critères de validation** : `coordinate_quality == "verified_polygon"` sur 100 % des sites envoyés au module CV ; zéro paire site–centrale franchissant la frontière SGCC/CSG sans flag explicite d'interconnexion.

### Étape 3 — Collecte, contrôle qualité et historisation des données énergétiques et climatiques
* **Données** : Ember Subnational Monthly, ERA5 (température 2 m et précipitations totales sur provinces minières), Climate TRACE API v7 (panel cylindré), Sentinel-5P TROPOMI ($\text{NO}_2/\text{SO}_2$ sur clusters de fonderies).
* **Traitements** : Corriger [ember.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/ember.py) pour préserver toutes les filières (`Coal`, `Hydro`, `Wind`, `Solar`) via `Is aggregated source` ; calculer `CDD`, `HDD`, anomalie hydroélectrique $Z_{\text{hydro}, p, t}$ et *Grid Stress Index* ; historiser chaque collecte avec cache HTTP local, hash SHA-256 du fichier brut et double date (`observation_date`, `available_at`).
* **Bibliothèques Python** : `requests-cache` ou `httpx`, `xarray` + `cdsapi` (ERA5), `duckdb` + `pyarrow`.
* **Livrables** : Table Silver `energy_indicators_bitemporal.parquet` et rapport automatisé de complétude/fraîcheur (selon Pipino et al. 2002 cité dans le sujet ENPC).
* **Critères de validation** : Présence vérifiée des 31 provinces sur chaque mois agrégé ; conservation stricte des `NaN` (jamais remplacés par `0`).

### Étape 4 — Collecte des données de production, commerce provincial (GACC / Comext) et prix
* **Données** : Exports provinciaux mensuels GACC (`28418010`, `72028010`, `81041100`, `284690...`), imports mensuels UE-27 Eurostat Comext (`DS-045409`), quotas semestriels MNR, volumes semestriels des 5 sociétés cotées, séries de prix spot publics (APT, FeW, Mg, Dy oxyde) et événements GDELT (`限电`, quotas, arrêts).
* **Traitements** : Construire les connecteurs `eurostat_comext.py` et l'importateur normalisé `gacc_customs.py` ; séparer strictement `product_form` (`WO3_concentrate`, `APT`, `FeW`, `Mg_ingot`, `Dy_oxide`) et `value_nature` (`observed_production`, `trade_export_province`, `trade_import_eu`, `spot_price`).
* **Bibliothèques Python** : `requests`, `pandas`, `chinese-calendar`, `gdeltdoc`.
* **Livrables** : `mineral_flows_and_prices.parquet` + jeu d'événements historiques annotés `annotated_supply_shocks_2019_2026.csv` (livrable exigé par la fiche ENPC !).
* **Critères de validation** : Zéro mélange d'unités (tonnes brutes vs tonnes $\text{WO}_3$ contenu vs tonnes W métal) ; alignement exact avec les chocs connus (sept. 2021, août 2022, contrôles d'export 2023–2025).

### Étape 5 — Modélisation statistique Énergie–Production et Backtest hors échantillon
* **Données** : Tables Silver des étapes 3 et 4 + catalogue d'événements annotés.
* **Traitements** : Désaisonnalisation STL avec calendrier lunaire ; CCF pré-blanchie + Benjamini-Hochberg ; Projections Locales de Jordà en panel provincial avec effets fixes $(\alpha_p, \tau_t)$ et erreurs Driscoll-Kraay ; détection de ruptures hors-ligne (`ruptures` PELT) vs en ligne causale (CUSUM robuste / BOCPD) avec filtre de signe Prix–Quantité.
* **Bibliothèques Python** : `statsmodels`, `linearmodels`, `scipy`, `ruptures`.
* **Livrables** : Notebook/script reproductible de benchmark économétrique, courbes IRF avec intervalles de confiance à 95 %, tableau comparatif Precision / Recall / False Alarm Rate / $\Delta_{\text{net}}$ (Baseline Z-score MAD vs PELT vs BOCPD/Panel).
* **Critères de validation** : Absence totale de fuite d'information temporelle (évaluation en fenêtre glissante / *expanding window* respectant `available_at`).

### Étape 6 — POC Computer Vision sur les 5 sites miniers et bassins pilotes
* **Données** : Cubes spatio-temporels **Sentinel-2 L2A** (bandes 10 m/20 m + masque SCL) et **Sentinel-1 RTC** (VV, VH) extraits uniquement sur les polygones vérifiés (+ buffer 3 km) de 2020 à 2026 via STAC Copernicus / Planetary Computer.
* **Traitements** : Masquage nuages/ombres via SCL ; calcul des séries MNDWI (bassins de résidus), BSI (zones excavées), variance SAR $\sigma^0_{\text{VH}}$ ; extraction d'embeddings **Clay v1.5 / Prithvi-EO-2.0** et distance cosinus inter-annuelle à mois constant ; calcul de $(\text{IAMI}_{i,t}, A_{i,t}, C_{i,t})$.
* **Bibliothèques Python** : `pystac-client`, `odc-stac` ou `stackstac`, `rasterio`, `xarray`, `torch`, `torchgeo`.
* **Livrables** : Module `src/sc_sentinel/cv_iami/`, séries temporelles IAMI sur les 5 sites pilotes, validation quantitative face à la production semestrielle CMOC (Sandaozhuang) et test de continuité sous mousson (Jiangxi).
* **Critères de validation** : Stabilité saisonnière sur le buffer témoin rural ($|A_{\text{buffer}, t}| < 1{,}5$ hors événement météo) et corrélation de rang positive avec l'activité minière connue sans dérive liée à l'angle solaire.

### Étape 7 — Extension aux fonderies (Thermique/Gaz) et aux ports Chine–Europe
* **Données** : **VIIRS Nightfire**, **Landsat 8/9 LST**, **Sentinel-5P TROPOMI** sur fonderies Mg (Fugu) et FeW ; **IMF PortWatch API** sur les ports d'export chinois (Xiamen, Guangzhou, Tianjin, Shanghai) et les ports d'entrée européens identifiés via Comext (Rotterdam, Anvers, Hambourg).
* **Traitements** : Extraction de $\Delta\text{LST}_{i,t}$ et des colonnes verticales $\text{SO}_2/\text{NO}_2$ corrigées du vent/saison ; ingestion automatisée PortWatch (moyennes mobiles 7 j et 28 j des `portcalls` et `import/export_cargo` pour filtrer le bruit météo/week-end).
* **Bibliothèques Python** : `requests` (pagination ArcGIS REST PortWatch), `rasterio`, `xarray`, `ruptures`.
* **Livrables** : Connecteurs `portwatch.py` et `thermal_plume.py`, cartographie empirique des ports réels par matière.
* **Critères de validation** : Chute nette du signal thermique/$\text{SO}_2$ sur Fugu en sept.–oct. 2021 ($A_{i,t} < -3$) précédant l'alerte industrielle européenne.

### Étape 8 — Moteur de fusion Espace-État et tableau de bord Early Warning explicable
* **Données** : Ensemble des features et scores d'anomalie normalisés (Amont Énergie, Amont CV/Thermique, Événements GDELT, Transport PortWatch, Aval Comext/Prix).
* **Traitements** : Implémenter le modèle latent de corroboration de la fiche ENPC : chaque source $s$ produit un résidu standardisé $z_{i,t}^{(s)}$ pondéré par sa confiance dynamique $C_{i,t}^{(s)}$ et son délai structurel $\ell_s$ le long du graphe orienté `Mine/Fonderie` $\rightarrow$ `Province/Douane Chine` $\rightarrow$ `Port Chinois` $\rightarrow$ `Port UE`. Générer des cartes d'alerte JSON/Markdown traçables jusqu'à l'observation brute.
* **Bibliothèques Python** : `networkx` (graphe multilayer supply chain), `statsmodels` (Kalman / Dynamic Factor), `streamlit` ou `folium` (prototype léger de visualisation demandé dans les livrables ENPC).
* **Livrables** : Dictionnaire complet des features, moteur d'alerte reproductible, évaluation du gain de corroboration multi-sources et prototype visuel.
* **Critères de validation** : Réduction démontrée du taux de fausses alarmes grâce à la corroboration multi-sources (ex. alerte de niveau Élevé déclenchée uniquement si $\ge 2$ familles de sources indépendantes convergent) et traçabilité 100 % reproductible (`signal_id` $\rightarrow$ `feature_id` $\rightarrow$ `raw_observation_id`).

---

## F. Audit architectural et propositions d'amélioration du code

Conformément à votre consigne, nous ne réécrivons pas le dépôt à l'aveugle : voici l'architecture cible évolutive et la liste ordonnée des modifications chirurgicales à apporter au pipeline existant ([tungsten_energy_pipeline](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline)).

### F.1. Contrat de données canonique (Bronze $\rightarrow$ Silver $\rightarrow$ Features $\rightarrow$ Signals)

Pour respecter strictement l'équation du projet ENPC et vos 8 principes méthodologiques, toutes les sources doivent converger en couche **Silver** vers un schéma tabulaire unique (`Parquet` + requêtage `DuckDB`, tout en conservant les exports `.csv` / `.geojson` pour QGIS) :

| Colonne | Type | Rôle méthodologique |
|---|---|---|
| `obs_id` | `str` (UUID/hash) | Clé primaire immuable reliant tout signal à sa donnée d'origine |
| `entity_id` | `str` | Identifiant typé (`FAC-0006`, `USGS-W-MINE-01`, `CN-JX`, `PORT-XMN`, `EU27`) |
| `commodity` | `enum` | `tungsten` \| `dysprosium` \| `magnesium` \| `multi_energy` |
| `product_form` | `enum` | `ore_rom` \| `WO3_concentrate` \| `APT` \| `FeW` \| `W_powder` \| `Mg_primary` \| `Dy_oxide` \| `electricity` |
| `metric` | `str` | Nom précis (`electricity_generation_hydro`, `export_quantity`, `tailings_mndwi_area`) |
| `value` / `unit` | `float` / `str` | Valeur numérique (`NaN` préservé, jamais remplacé par `0`) et unité physique explicite (`TWh`, `t_gross`, `K`) |
| `value_nature` | `enum` | `observed` \| `estimated_model` \| `indirect_proxy` \| `synthetic_demo` |
| `spatial_level` | `enum` | `verified_polygon` \| `verified_point` \| `approx_centroid` \| `province` \| `port` \| `national` |
| `observation_start` / `end` | `date` | Période physique couverte par la mesure |
| `available_at` | `datetime` | **Date réelle de disponibilité/publication** (interdit le *look-ahead bias* en backtest) |
| `confidence_score` | `float [0,1]` | Qualité intrinsèque de l'observation (ex. couverture hors nuages, complétude) |
| `source_id` / `raw_ref` | `str` | Référence exacte au fichier brut mis en cache dans `data/raw/` |

---

### F.2. Plan de refactoring priorisé sur le code existant (sans casse des tests actuels)

#### Priorité 1 — Corrections immédiates de fiabilité (Patchs P0 sur les modules existants)
1. **[correlation.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/analysis/correlation.py#L118-L169)** :
   * Grouper explicitement `en_region` par `["energy_metric", "energy_source"]` avant l'alignement calendaire pour permettre d'analyser simultanément `Total`, `Hydro`, `Coal` et `Grid_Stress` sans jamais moyenner des métriques différentes.
   * Remplacer `[np.inf, -np.inf]` par `np.nan` après `pct_change()` avant `.dropna()` pour éliminer le crash `scipy.stats.pearsonr` lorsqu'un actif passe par `0`.
   * Ajouter le calcul de la $q$-value ajustée **Benjamini-Hochberg (`fdr_bh_qvalue`)** dans la table de sortie.
2. **[pipeline.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/pipeline.py#L226-L248)** :
   * Router explicitement `data_level == "trade_proxy"` (au niveau provincial pour GACC ou national pour Comtrade/Comext) avec un avertissement automatique dans `interpretation` rappelant qu'il s'agit d'un flux commercial et non d'une production minière.
   * Séparer les réponses JSON brutes (`data/raw/climate_trace/asset_*.json`) de la table consolidée mensuelle qui doit être écrite dans `data/processed/climate_trace_nearby_emissions_monthly.csv` (conformément au README).
3. **[ember.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/ember.py#L45-L129)** :
   * Prendre en charge la colonne `Is aggregated source` du schéma Ember moderne, exporter proprement les séries provinciales par filière (`Hydro`, `Coal`, `Share of Hydro`) vers le module d'analyse, et dans `national_energy_for_join`, vérifier le seuil minimal de provinces déclarantes (`n_provinces == 31`) avant sommation.
4. **[climate_trace.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/climate_trace.py#L67-L154) & [facilities.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/facilities.py#L38-L40)** :
   * Restreindre par défaut l'appariement spatial des centrales à la **même province** (ou même opérateur réseau SGCC/CSG), imposer un **panel cylindré d'actifs** dans `monthly_nearby_power_proxy` pour éviter les sauts de périmètre, et ajouter l'état `"verified"` dans `coordinate_quality` dès qu'un site possède des coordonnées/polygones validés.

#### Priorité 2 — Extensions modulaires sans refonte globale
5. **[usgs.py](file:///c:/Users/coren/Documents/Projet-supply-chain/tungsten_energy_pipeline/src/tungsten_energy/sources/usgs.py)** + nouveau module `src/tungsten_energy/sources/gem.py` : Ajouter la lecture de la couche de lignes de transport électrique du GDB USGS et l'importateur Excel **Global Energy Monitor** (incluant le flag `captive_industry`), puis unifier la table des centrales candidates (`discover` $\rightarrow$ `fetch-energy`).
6. Nouveaux connecteurs ouverts `eurostat_comext.py`, `gacc_loader.py` et `portwatch.py` : Alimenter automatiquement le pipeline en données réelles multi-matières (W, Mg, Dy) avec cache disque et gestion d'erreurs HTTP exponentielle (*retry with backoff*).
7. Module `analysis/regime_detection.py` : Ajouter les détecteurs exigés par le cadrage ENPC 3A (Z-score MAD saisonnier, `ruptures` PELT hors-ligne, CUSUM/BOCPD causal en ligne et Projections Locales en panel) avec un harnais d'évaluation sans fuite temporelle sur les événements historiques annotés.
