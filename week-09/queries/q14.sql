WITH scored AS (
  SELECT price / floor_area_sqm AS psm,
    NTILE(4) OVER (ORDER BY price / floor_area_sqm) AS quartile
  FROM resales
)
SELECT quartile, COUNT(*) AS n, ROUND(MIN(psm)) AS min_psm, ROUND(MAX(psm)) AS max_psm
FROM scored
GROUP BY quartile
ORDER BY quartile;