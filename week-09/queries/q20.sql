WITH stats AS (
  SELECT AVG(price / floor_area_sqm) AS mean_psm,
    AVG((price / floor_area_sqm) * (price / floor_area_sqm))
      - AVG(price / floor_area_sqm) * AVG(price / floor_area_sqm) AS variance
  FROM resales
)
SELECT resales.month, resales.flat_type, resales.price,
  ROUND(resales.price / resales.floor_area_sqm) AS psm
FROM resales, stats
WHERE (resales.price / resales.floor_area_sqm - stats.mean_psm)
    * (resales.price / resales.floor_area_sqm - stats.mean_psm) > 9 * stats.variance
ORDER BY psm DESC
LIMIT 10;