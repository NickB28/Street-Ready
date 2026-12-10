WITH monthly AS (
  SELECT towns.name AS town, resales.month AS month, ROUND(AVG(resales.price)) AS avg_price
  FROM resales JOIN towns ON towns.id = resales.town_id
  WHERE flat_type = '4 ROOM'
  GROUP BY town,month
)
SELECT town, month, avg_price,
  avg_price - LAG(avg_price) OVER (PARTITION BY town ORDER BY month) AS change
FROM monthly
ORDER BY town, month;