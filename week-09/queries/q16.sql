WITH yearly AS (
  SELECT towns.name AS town, substr(resales.month, 1, 4) AS year, AVG(resales.price) AS avg_price
  FROM resales JOIN towns ON towns.id = resales.town_id
  WHERE resales.flat_type = '4 ROOM' AND substr(resales.month, 1, 4) BETWEEN '2019' AND '2025'
  GROUP BY town, year
), changes AS (
  SELECT town, year,
    avg_price > LAG(avg_price) OVER (PARTITION BY town ORDER BY year) AS rose
  FROM yearly
)
SELECT town
FROM changes
WHERE rose IS NOT NULL
GROUP BY town
HAVING MIN(rose) = 1 AND COUNT(*) = 6
ORDER BY town;