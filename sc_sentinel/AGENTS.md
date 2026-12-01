# Instructions Codex / Agents — sc-sentinel-pipeline

## Mission
Développer un pipeline de recherche traçable pour examiner les liens possibles entre disponibilité/production électrique en Chine et production de tungstène. Toute nouvelle fonctionnalité doit préserver la provenance, le niveau géographique, l'unité, la période et le caractère observé/estimé/proxy de chaque donnée.

## Règles scientifiques non négociables
1. **Proximité ≠ relation contractuelle ni connexion électrique.** Ne jamais écrire qu'une centrale alimente une mine sans preuve réseau/contrat.
2. **Émissions Climate TRACE ≠ production électrique.** Les séries mensuelles d'émissions doivent rester nommées `emissions`; ne pas les renommer MWh ou génération.
3. **Ember = génération électrique provinciale**, pas consommation ou livraison à une usine.
4. **Production tungstène :** ne jamais mélanger le minerai/concentré, WO3, APT, FeW, les poudres et les exportations. Conserver produit exact, teneur, unité, niveau géographique et source.
5. **Coordonnées inventaire utilisateur :** plusieurs points sont des centroïdes approximatifs. Ils servent à rechercher des candidats, pas à extraire directement des pixels d'usine sans délimiter le site.
6. Ne pas produire de résultats empiriques à partir de la démo : toute sortie synthétique porte `SYNTHETIC` dans son nom et une mention explicite.
7. Une corrélation ou une avance statistique n'est pas une causalité. Ne pas annoncer une anticipation de 10 jours sans backtest historique hors échantillon.

## Architecture
- `src/sc_sentinel/sources/` : adaptateurs API, téléchargement et normalisation par source.
- `src/sc_sentinel/analysis/` : fonctions analytiques pures sans appels réseau.
- `src/sc_sentinel/pipeline.py` : orchestration, chemins et exports.
- `config/` : paramètres et inventaires de référence.
- `data/raw/` : réponses brutes, jamais écrasées par des sorties transformées sauf si la source est ré-téléchargée explicitement.
- `data/processed/` : tables normalisées, candidates et jointures.
- `reports/` : résultats et graphiques.
- `tests/` : tests sans réseau, déterministes.

## Conventions de données
- Dates mensuelles : premier jour de mois, `YYYY-MM-01`.
- Coordonnées : WGS84 latitude/longitude en degrés décimaux.
- Chaque table source doit conserver au minimum `source`, `source_url`, date/période et note qualité.
- Les sorties de proximité doivent contenir la distance et la précision des coordonnées des deux côtés.
- Les séries doivent conserver les identifiants d'actifs et les unités d'origine.

## Développement
- Python 3.10+.
- Ajouter des tests pour chaque adaptateur et chaque logique de jointure/retard.
- Tous les appels réseau doivent avoir un timeout, une pagination si nécessaire, un User-Agent et une gestion des erreurs.
- Ne jamais mettre de clé API ou identifiant privé dans les fichiers versionnés. Utiliser `.env` local non suivi.
- Ne pas télécharger de gros fichiers automatiquement sans action explicite. Le géodatabase USGS est fourni manuellement par l'utilisateur, voir `data/raw/usgs/README.md`.
- Préférer les interfaces et schémas explicites. Les changements de schéma source doivent échouer avec un message clair plutôt que produire des colonnes silencieusement erronées.
- Avant de conclure : exécuter `pytest`, `python -m sc_sentinel.cli demo` et `python -m compileall src`.

## Priorités produit
1. Fiabiliser le rapprochement spatiale (sites / centrales / lignes).
2. Obtenir des séries de génération provinciales et d'émissions par centrale.
3. Importer une série tungstène mensuelle cohérente.
4. Valider les corrélations et les faux signaux.
5. Seulement ensuite ajouter télédétection/Computer Vision ou causal inference.
