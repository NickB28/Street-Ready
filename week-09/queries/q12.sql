WITH monthly AS (
  SELECT towns.name AS town, resales.month AS month, ROUND(AVG(resales.price)) AS avg_price,
  substr(month, 1, 4) * 12 + substr(month, 6, 2) AS month_index
  FROM resales JOIN towns ON towns.id = resales.town_id
  WHERE flat_type = '4 ROOM'
  GROUP BY town,month
)
SELECT town, month, avg_price, 
  CASE WHEN month_index - LAG(month_index) OVER (PARTITION BY town ORDER BY month) =1 THEN avg_price - LAG(avg_price) OVER (PARTITION BY town ORDER BY month) END AS change
FROM monthly
ORDER BY town, month;