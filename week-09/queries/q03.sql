SELECT flat_type, ROUND(AVG(price / floor_area_sqm), 0) AS avg_psm
FROM resales
GROUP BY flat_type
ORDER BY avg_psm;
