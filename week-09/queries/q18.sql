SELECT towns.name AS town, resales.flat_type,
  ROUND(AVG(CASE WHEN resales.remaining_lease_months < 720
    THEN resales.price / resales.floor_area_sqm END)) AS psm_under_60,
  ROUND(AVG(CASE WHEN resales.remaining_lease_months >= 960
    THEN resales.price / resales.floor_area_sqm END)) AS psm_80_plus
FROM resales JOIN towns ON towns.id = resales.town_id
WHERE resales.remaining_lease_months IS NOT NULL
GROUP BY towns.name, resales.flat_type
HAVING psm_under_60 IS NOT NULL AND psm_80_plus IS NOT NULL
ORDER BY psm_80_plus - psm_under_60 DESC
LIMIT 10;