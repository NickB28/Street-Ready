SELECT flat_model,
  ROUND(AVG(CASE WHEN month LIKE '2020%' THEN price END)) AS avg_2020,
  ROUND(AVG(CASE WHEN month LIKE '2025%' THEN price END)) AS avg_2025,
  ROUND(100.0 * (AVG(CASE WHEN month LIKE '2025%' THEN price END)
    / AVG(CASE WHEN month LIKE '2020%' THEN price END) - 1), 1) AS pct_change
FROM resales
WHERE month LIKE '2020%' OR month LIKE '2025%'
GROUP BY flat_model
HAVING avg_2020 IS NOT NULL AND avg_2025 IS NOT NULL
ORDER BY pct_change DESC
LIMIT 5;