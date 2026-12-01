# Prochaines étapes recommandées

## Étape 1 — Valider les sites industriels

1. Ouvrir `data/processed/facility_geolocation_review.csv`.
2. Les 29 points de l'inventaire utilisateur sont des centroïdes approximatifs : rechercher l'emprise exacte de l'usine via ses coordonnées, son adresse, ses permis et ses vues satellite.
3. Confirmer si le site est encore en activité et s'il traite vraiment le tungstène.
4. Ne pas assimiler une raffinerie APT à une mine : les intrants, les consommations et les séries de production ne sont pas les mêmes.

## Étape 2 — Ajouter les centrales et le réseau électrique

1. Télécharger la geodatabase USGS Chine (voir `data/raw/usgs/README.md`).
2. Lister les couches avec `list-layers` ; renseigner `usgs_power_layer` dans `config/settings.yaml` seulement si l'auto-détection ne retrouve pas la bonne couche.
3. Lancer `discover` avec un rayon exploratoire de 50 à 100 km.
4. Ouvrir `power_assets_discovered.geojson`, `china_tungsten_facilities_all.geojson` et `site_power_candidate_links.geojson` dans QGIS.
5. Vérifier chaque centrale sur image satellite et sa présence/son statut ; vérifier aussi la proximité des lignes et sous-stations disponibles.

## Étape 3 — Collecter les séries électriques

1. Exécuter `fetch-energy` pour importer la génération mensuelle Ember par province.
2. Exécuter/contrôler la collecte Climate TRACE ; elle renvoie des émissions estimées par actif, et non les MWh générés.
3. Contrôler les périodes manquantes, les unités et la couverture des centrales thermiques.
4. Pour une relation plus directe, rechercher des données de consommation électrique de l'usine (compteur, fournisseur, rapport ESG, permis énergétique) plutôt qu'une simple centrale proche.

## Étape 4 — Obtenir une série de tungstène

Sources envisageables :

- **USGS** : bon pour capacités et production annuelle par pays, mais généralement insuffisant pour une relation mensuelle à l'échelle d'une mine.
- **FerroAlloyNet** : publie des indicateurs mensuels APT, ferrotungstène, taux d'exploitation et consommation ; l'API Tungsten est sur abonnement. Vérifier le droit d'utilisation et la définition exacte avant automatisation : https://www.ferroalloynet.com/api/ et https://m.ferroalloynet.com/Tungsten/statistics/.
- **SMM / Antaike / rapports sectoriels** : peuvent proposer des séries mensuelles de concentré et APT, parfois sous abonnement ou dans des rapports ponctuels.
- **UN Comtrade** : exporter les données mensuelles HS 2611 comme proxy commercial seulement, pas comme mesure de production : https://comtradeapi.un.org/.

Introduire les données dans `data/raw/tungsten/tungsten_production_monthly.csv`. Garder séparés WO3/concentré, APT, ferrotungstène et exportations.

## Étape 5 — Tester la relation

1. Pour une analyse provinciale, comparer une série de tungstène par province à la génération Ember de la même province.
2. Pour une analyse mine/usine, comparer la série de production identifiée par `facility_id` aux émissions des centrales proches Climate TRACE, mais uniquement comme test exploratoire.
3. Examiner les niveaux, variations mensuelles, variations sur 12 mois et retards 0–6 mois.
4. Tester la robustesse, les événements indépendants et les facteurs de confusion.
5. Ne conclure à un effet causal que si une preuve de l'exposition électrique du site et des contrôles supplémentaires sont disponibles.
