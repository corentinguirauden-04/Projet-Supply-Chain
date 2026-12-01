# Supply Chain Sentinel — Briefing Multi-Sources à 4 Capteurs & Vérité Terrain (2019–2026)

> **4 Sources amont indépendantes (100 % open data gratuit) :** (1) Énergie Ember (31 provinces), (2) Satellite Planetary Computer IAMI (Landsat Thermique + Sentinel-2 L2A avec masque neige `NDSI`), (3) Ports IMF PortWatch (AIS journalier), (4) Presse Google News RSS + Classifieur NLP supervisé (`F1 = 0.90`).
> **Vérité aval douanière :** Importations mensuelles UE-27 Eurostat Comext (`CN8 810411/19`, `284180/810110`, `HS6 280530`).

## 1. Réduction de la fatigue d'alarme (volume brut d'alertes sur 94 mois)

| Métal critique | Mois évalués | Mois avec >= 1 capteur actif | Mois corroborés (>= 2/4 capteurs) | Réduction du volume d'alertes | Statut actuel (Oct. 2026) | Score Risque /100 | Confiance |
|---|---:|---:|---:|---:|---|---:|---:|
| **Dysprosium** | 94 | 15 (16.0%) | **1 (1.1%)** | **-93.3%** | CALME | **28.1** | 0.85 |
| **Magnesium** | 94 | 14 (14.9%) | **5 (5.3%)** | **-64.3%** | CALME | **19.4** | 0.85 |
| **Tungsten** | 94 | 24 (25.5%) | **4 (4.3%)** | **-83.3%** | CALME | **37.2** | 0.85 |

## 2. Validation sur Vérité Terrain Historique : Rappel = 6/6 crises (100%), Gain moyen = +100.5 jours avant Eurostat

| Crise historique | Métal | Type | Détectée ? | 1er capteur déclenchant (dispo réelle) | Creux livraisons UE (Eurostat) | Gain d'anticipation vs Eurostat |
|---|---|---|---|---|---|---:|
| Crise énergétique Dual-Control à Fugu / Yulin (Shaanxi) | **Magnesium** | Physique (Énergie + Fours) | **OUI (Corroborée)** | Satellite IAMI (`2021-10-01`) | 2021-10 (8955.4 t, -13%) | **+75 j** |
| Contraintes énergétiques & logistiques printemps 2022 (Shaanxi/Shanxi) | **Magnesium** | Physique (Énergie + Fours) | **OUI (Corroborée)** | Satellite IAMI (`2022-03-17`) | 2022-06 (11648.5 t, +4%) | **+150 j** |
| Canicule & Sécheresse hydroélectrique du bassin du Yangtsé (Jiangxi/Hunan) | **Tungsten** | Physique (Sécheresse % Hydro) | **OUI (Pré-alerte 1/4)** | Énergie Ember (`2022-09-25`) | 2022-08 (0.1 t, -100%) | **+20 j** |
| Contrôles MOFCOM à l'exportation sur le Tungstène & l'APT (4 fév. 2025) | **Tungsten** | Réglementaire (Contrôle Export) | **OUI (Pré-alerte 1/4)** | Presse Google News NLP (`2025-02-04`) | 2025-02 (41.8 t, -48%) | **+69 j** |
| Licences MOFCOM sur le Dysprosium & 7 Terres Rares Lourdes (4 avr. 2025) | **Dysprosium** | Réglementaire (Contrôle Export) | **OUI (Pré-alerte 1/4)** | Presse Google News NLP (`2025-04-04`) | 2025-08 (4.2 t, -86%) | **+194 j** |
| Flambée record et pénurie mondiale d'APT sous quotas chinois (2026) | **Tungsten** | Réglementaire & Pénurie Marché | **OUI (Corroborée)** | Presse Google News NLP (`2026-01-09`) | 2026-02 (0.0 t, -100%) | **+95 j** |

## 3. Épisodes corroborés (>= 2 capteurs sur 4) et alertes d'embargo export

| Date | Métal | Niveau | Score Risque /100 | Confiance | Preuves traçables |
|---|---|---|---:|---:|---|
| 2024-06 | Dysprosium | `ELEVE_CORROBORE` | **58.6** | 0.95 | Ember GridStress=2.04 + Presse NLP Stress=1.88 [MINE_LOGISTIQUE: Rare Earth Mining Taking Heavy Toll in Myanmar’s Kachin...] |
| 2025-04 | Dysprosium | `PRE_ALERTE_MONOSOURCE` | **63.2** | 0.85 | Presse NLP Stress=1.96 [CONTROLE_EXPORT: China hits back at US tariffs with export controls on k...] |
| 2025-07 | Dysprosium | `PRE_ALERTE_MONOSOURCE` | **68.8** | 0.85 | Presse NLP Stress=2.36 [CONTROLE_EXPORT: China’s rare earth export curbs hit another industry! A...] |
| 2021-09 | Magnesium | `ELEVE_CORROBORE` | **70.6** | 0.86 | Ember GridStress=2.01 + Satellite IAMI Z=-2.78 (2021-09-28) |
| 2021-10 | Magnesium | `ELEVE_CORROBORE` | **67.6** | 0.95 | Ember GridStress=2.01 (t-1) + Satellite IAMI Z=-2.78 (2021-09-28) + Presse NLP Stress=3.91 [PENURIE_MARCHE: EU leaders signal alarm over Chinese magnesium crunch (...] |
| 2022-03 | Magnesium | `ELEVE_CORROBORE` | **73.7** | 0.90 | Ember GridStress=2.60 + Satellite IAMI Z=-2.20 (2022-03-14) |
| 2022-04 | Magnesium | `ELEVE_CORROBORE` | **67.7** | 0.90 | Ember GridStress=2.04 + Satellite IAMI Z=-2.20 (2022-03-14) |
| 2025-02 | Magnesium | `ELEVE_CORROBORE` | **63.1** | 0.90 | Ember GridStress=2.06 + Satellite IAMI Z=-2.01 (2025-02-27) |
| 2021-08 | Tungsten | `ELEVE_CORROBORE` | **65.3** | 0.89 | Ember GridStress=2.16 + Satellite IAMI Z=-3.25 (2021-07-09) |
| 2023-08 | Tungsten | `ELEVE_CORROBORE` | **68.7** | 0.88 | Ember GridStress=1.98 + Satellite IAMI Z=-4.58 (2023-08-13) |
| 2025-02 | Tungsten | `PRE_ALERTE_MONOSOURCE` | **79.3** | 0.85 | Presse NLP Stress=3.35 [CONTROLE_EXPORT: Shares of China tungsten producers rally on Beijing's l...] |
| 2026-01 | Tungsten | `ELEVE_CORROBORE` | **82.4** | 0.95 | Ember GridStress=1.86 (t-1) + Presse NLP Stress=3.34 [CONTROLE_EXPORT: Chinese tungsten product prices surge over 200% in 2025...] |
| 2026-06 | Tungsten | `PRE_ALERTE_MONOSOURCE` | **74.8** | 0.85 | Presse NLP Stress=2.87 [CONTROLE_EXPORT: China’s tungsten export controls disrupt Japan’s WF6 su...] |
| 2026-07 | Tungsten | `ELEVE_CORROBORE` | **70.1** | 0.92 | Satellite IAMI Z=-2.43 (2026-07-08) + Presse NLP Stress=2.87 [CONTROLE_EXPORT: China’s tungsten export controls disrupt Japan’s WF6 su...] |