# Sources de données et rôle dans le pipeline

Vérification documentaire : 24 novembre 2026.

## 1. Géolocalisation des sites et des centrales

### USGS — China GIS, 2023
- Page : https://www.usgs.gov/data/compilation-geospatial-data-gis-mineral-industries-and-related-infrastructure-peoples-republic
- DOI : https://doi.org/10.5066/P9HK2K8I
- Le jeu comprend notamment des installations de production et de transformation minières, des installations de production électrique et des lignes de transport électrique.
- Licence indiquée : CC0 1.0 Universal.
- Source de géolocalisation prioritaire pour la recherche de centrales. Il s'agit d'une compilation publiée en 2023 : statut et présence réelle à vérifier.

### USGS Open-File Report 2026-1018
- Rapport : https://pubs.usgs.gov/publication/ofr20261018/full
- Pamphlet : https://pubs.usgs.gov/of/2026/1018/ofr20261018_pamphlet.pdf
- Le tableau 5 indique les trois mines pilotes de tungstène (Sandaozhuang, Kuimeishan et Dangping), leurs coordonnées WGS84 et capacités annuelles de concentré WO3.
- Les valeurs du rapport se rapportent à une base de capacité 2023, publiée en 2026 ; ce ne sont pas des valeurs mensuelles observées de production.

### OpenStreetMap / Overpass
- Documentation : https://wiki.openstreetmap.org/wiki/Overpass_API
- API : https://overpass-api.de/api/interpreter
- Tags retenus : `power=plant` et `power=generator`.
- Licence OpenStreetMap : ODbL. Couverture communautaire variable ; ne pas considérer l'absence d'un objet comme preuve d'absence d'une centrale.

## 2. Production électrique régionale

### Ember — China Electricity Data
- Page : https://ember-energy.org/data/china-electricity-data/
- Le jeu publie des données mensuelles et annuelles de génération électrique, émissions du secteur électrique et intensité carbone pour 31 régions provinciales chinoises.
- La méthodologie Ember Chine (mise à jour août 2026) indique que la génération mensuelle est disponible depuis 2016 : https://storage.googleapis.com/emb-prod-bkt-publicdata/public-downloads/ember_china_generation_methodology.pdf
- Les données sont provinciales, pas au niveau de chaque centrale ni de chaque usine. Ember précise que les séries sont construites à partir de plusieurs sources et méthodes d'estimation.
- Licence du contenu Ember : CC BY 4.0 ; citer Ember et indiquer les modifications.

## 3. Activité des centrales individuelles

### Climate TRACE — API v7
- Documentation : https://api.climatetrace.org/v7/docs/index.html
- Données et API : https://climatetrace.org/data
- Les actifs individuels peuvent être filtrés par secteur, année et localisation. L'API source par ID permet une série mensuelle d'émissions depuis janvier 2021.
- Les valeurs mensuelles utilisées dans le projet sont des estimations d'émissions (gaz `co2e_100yr` par défaut). Elles ne sont pas converties en MWh et ne prouvent pas la quantité d'électricité livrée à une mine.
- L'API est une version beta et Climate TRACE recommande de vérifier les données et de limiter le volume de requêtes.

## 4. Production ou activité tungstène

### USGS
- Chine : https://www.usgs.gov/centers/national-minerals-information-center/china
- Mineral Commodity Summaries et rapports USGS adaptés à la production annuelle et aux capacités ; pas une série publique mensuelle mine par mine dans le pipeline.

### FerroAlloyNet
- Statistiques tungstène : https://m.ferroalloynet.com/Tungsten/statistics/
- API : https://www.ferroalloynet.com/api/
- Pistes de données de marché mensuelles, notamment production/taux d'exploitation pour les étapes APT et ferrotungstène. L'accès automatisé est soumis à abonnement/licence ; vérifier les conditions avant collecte.

### UN Comtrade
- Statistiques : https://comtrade.un.org/en/trade-statistics
- Documentation API : https://comtradeapi.un.org/
- Les exportations mensuelles de HS 2611 (minerais et concentrés de tungstène) peuvent être utilisées comme proxy commercial. Elles ne sont pas une mesure de production minière et sont influencées par les stocks, le commerce, les réexportations et les mesures douanières.

## 5. Ce qu'il faut distinguer

- **Centrale :** capacité installée, génération électrique, émissions estimées.
- **Province :** génération totale provinciale Ember.
- **Mine/usine :** consommation réelle ou énergie livrée, rarement publique.
- **Tungstène :** production de concentré/WO3, APT, ferrotungstène et exportations sont des variables différentes.

La proximité géographique identifie des centrales candidates. Elle ne prouve pas que celles-ci alimentent le site : l'électricité circule via un réseau interconnecté.
