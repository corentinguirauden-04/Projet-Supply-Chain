# Résumé de l'analyse énergie – tungstène

**Important :** ces tests mesurent des associations temporelles exploratoires, pas une causalité ni une relation contractuelle d'alimentation électrique.
Les données Ember sont provinciales. Les données Climate TRACE sont des émissions estimées de centrales proches, pas des MWh livrés au site.

## Dix associations avec la plus grande corrélation de rang absolue

Ce classement est exploratoire et ne constitue pas une preuve de causalité.

| Région | Produit / Flux | Niveau | Énergie | Transformation | Avance énergie (mois) | n | Spearman | p-value | q-FDR (BH) |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| China | EU27_import_magnesium_unwrought_other_CN8_81041900 | trade_proxy | china_total_generation_sum_of_provinces | levels | 0 | 93 | -0.519 | 0.0000 | 0.0000 |
| China | EU27_import_magnesium_unwrought_other_CN8_81041900 | trade_proxy | china_total_generation_sum_of_provinces | levels | 1 | 93 | -0.400 | 0.0001 | 0.0037 |
| China | EU27_import_magnesium_unwrought_998_CN8_81041100 | trade_proxy | china_total_generation_sum_of_provinces | yoy_pct_change | 6 | 81 | 0.380 | 0.0005 | 0.0166 |
| China | EU27_import_ferrotungsten_CN8_72028000 | trade_proxy | china_total_generation_sum_of_provinces | yoy_pct_change | 4 | 81 | 0.342 | 0.0018 | 0.0207 |
| China | EU27_import_ferrotungsten_CN8_72028000 | trade_proxy | china_total_generation_sum_of_provinces | monthly_pct_change | 0 | 92 | -0.328 | 0.0014 | 0.0207 |
| China | EU27_import_magnesium_unwrought_other_CN8_81041900 | trade_proxy | china_total_generation_sum_of_provinces | levels | 2 | 93 | -0.327 | 0.0014 | 0.0207 |
| China | EU27_import_magnesium_unwrought_998_CN8_81041100 | trade_proxy | china_total_generation_sum_of_provinces | yoy_pct_change | 0 | 81 | -0.327 | 0.0029 | 0.0276 |
| China | EU27_import_magnesium_unwrought_998_CN8_81041100 | trade_proxy | china_total_generation_sum_of_provinces | levels | 3 | 93 | -0.324 | 0.0015 | 0.0207 |
| China | EU27_import_magnesium_unwrought_other_CN8_81041900 | trade_proxy | china_total_generation_sum_of_provinces | levels | 5 | 93 | -0.324 | 0.0015 | 0.0207 |
| China | EU27_import_magnesium_unwrought_other_CN8_81041900 | trade_proxy | china_total_generation_sum_of_provinces | levels | 4 | 93 | -0.320 | 0.0018 | 0.0207 |

## Lecture

- `energy_lead_months = k` compare l'énergie du mois t au tungstène du mois t+k.
- Les niveaux peuvent être corrélés à cause de tendances communes ; examiner en priorité les variations mensuelles et les variations sur 12 mois.
- Vérifier les ruptures par des événements indépendants : restrictions électriques, quotas, maintenance, incidents, stocks et commerce.
- Pour parler d'une mine, la série tungstène doit être `data_level=mine` et `region=facility_id`. Pour Ember, utiliser `data_level=province` et un nom de province concordant.