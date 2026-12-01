# Méthodologie énergie – tungstène

## Question de recherche

Une perturbation de l'offre électrique dans la région ou de l'activité des centrales thermiques proches est-elle associée à une baisse ultérieure de la production/activité tungstène ?

## 1. Population de sites

L'inventaire utilisateur recense des installations chinoises associées au tungstène, dont beaucoup sont des raffineries de concentré, des fonderies et des sites aval. Elles ne sont pas toutes des mines. Trois mines pilotes ont été ajoutées avec coordonnées WGS84 depuis le tableau 5 de l'USGS OFR 2026-1018 : Sandaozhuang, Kuimeishan et Dangping.

Les coordonnées utilisateur sont décrites dans le fichier source comme centroïdes approximatifs de localités ou districts. Elles servent à une recherche exploratoire de candidats, pas à extraire un pixel ou une emprise d'usine. Un site précis doit être digitalisé/validé avant la télédétection ou l'analyse de connexion électrique.

## 2. Identification des centrales

1. Lire la couche électrique de la geodatabase USGS Chine (2023), après vérification du nom de couche.
2. Compléter avec OSM/Overpass (`power=plant`, `power=generator`).
3. Calculer les distances WGS84 entre chaque site industriel et chaque centrale candidate.
4. Conserver les distances, sources, capacités, combustibles et précision des coordonnées.
5. Sortir les relations jusqu'au rayon configuré (100 km par défaut), en conservant le rayon comme variable de sensibilité.

La distance n'est qu'un critère de découverte. Si les lignes électriques USGS sont utilisées ultérieurement, elles permettent d'étudier la proximité du réseau mais ne donnent pas, à elles seules, le flux d'électricité ni le fournisseur effectif.

## 3. Trois niveaux de mesure de l'énergie

### A. Ember — province

Génération électrique mensuelle en TWh pour les provinces. Mesure l'offre/génération régionale. Ce n'est ni la consommation de la mine ni un flux d'électricité vers le site.

### B. Climate TRACE — centrale proche

Les actifs individuels du secteur `power` sont géolocalisés. La série mensuelle accessible via API v7 est une série d'émissions estimées par actif. Le pipeline agrège les émissions d'actifs thermiques proches, en conservant le gaz et l'unité.

Cette variable est nommée `nearby_power_asset_monthly_emissions_proxy`. Elle n'est pas une série de production électrique en MWh. Elle est sensible au combustible, au rendement, aux facteurs d'émission et au dispatch du réseau.

### C. Consommation du site

C'est la mesure recherchée pour établir le lien le plus direct, mais elle est rarement publique pour une mine ou une usine individuelle. Les rapports ESG, permis environnementaux, données de réseau, contrats d'électricité ou données de compteur peuvent être explorés séparément.

## 4. Variable tungstène

La priorité est une production mensuelle de concentré, de préférence en t WO3 ou en t W contenu. Pour les sites de transformation, utiliser des séries distinctes d'APT ou de ferrotungstène. Les exportations HS 2611 sont un proxy commercial uniquement.

Les correspondances sont strictes :
- `data_level=mine` : `region` égale l'identifiant `USGS-W-MINE-xx` ;
- `data_level=facility` : `region` égale le `facility_id` de l'inventaire ;
- `data_level=province` : `region` égale le nom de province ;
- `trade_proxy` : jamais présenté comme une production physique de la mine.

## 5. Corrélations retardées

Pour chaque série compatible et chaque produit distinct :

- normaliser les dates au premier jour du mois ;
- réindexer sur un calendrier mensuel complet pour que le retard représente un vrai nombre de mois ;
- tester les niveaux, les variations mensuelles et les variations glissantes sur 12 mois ;
- calculer Pearson et Spearman pour les retards 0 à 6 mois ;
- imposer un minimum de 18 observations valides.

`energy_lead_months = k` signifie que l'énergie au mois t est comparée au tungstène au mois t+k.

Les p-values ne corrigent pas automatiquement les tests multiples dans ce MVP. Le classement des corrélations sert à orienter l'enquête, pas à conclure. Il faudra compléter par un backtest historique, des intervalles de confiance, une correction des tests multiples et des variables de contrôle (prix, quotas, stocks, maintenance, météo, saisonnalité, autres sources d'énergie et demande).

## 6. Conditions pour conclure à un lien

Une association devient plus crédible si :
- l'ordre temporel est stable sur plusieurs épisodes ;
- les séries sont à la même échelle spatiale et concernent la même étape industrielle ;
- une baisse d'énergie précède la baisse de production selon un délai cohérent ;
- les résultats tiennent après traitement de la saisonnalité et des tendances ;
- un événement indépendant (restriction électrique, maintenance, incident, annonce de production) confirme le mécanisme ;
- la relation n'est pas expliquée par une tendance commune ou un facteur de demande.

L'objectif d'une avance de 10 jours reste une hypothèse à mesurer, pas une performance garantie. Les données mensuelles ne peuvent pas démontrer une anticipation à 10 jours sans sources à fréquence journalière/hebdomadaire et un backtest daté.
