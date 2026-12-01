# Série mensuelle tungstène à fournir

Compléter `tungsten_production_monthly.csv` à partir du template. Les variables prioritaires sont la production mensuelle de concentré en t WO3 ou en tonnes de W contenu, puis la production APT et ferrotungstène dans des séries distinctes.

- `date`: premier jour du mois, format YYYY-MM-DD.
- `region`: nom de province (niveau province) ou `facility_id` (mine / usine).
- `metric`: produit exact (`WO3_concentrate`, `APT`, `ferrotungsten`, `tungsten_ore_export_HS2611`, etc.).
- `value`: valeur numérique.
- `unit`: unité explicite (`t WO3`, `t W content`, `t APT`, `t`, etc.).
- `data_level`: `mine`, `facility`, `province`, `national` ou `trade_proxy`.
- `source`, `source_url`, `quality_note`: provenance et statut observé/estimé/proxy.

Ne pas mélanger des produits différents. Une exportation HS 2611 n'est pas une mesure de production minière. Ne pas utiliser une série nationale comme si elle décrivait une mine ou une province.
