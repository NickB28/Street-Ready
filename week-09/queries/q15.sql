WITH ranked AS (
  SELECT towns.name AS town, resales.price,
    ROW_NUMBER() OVER (PARTITION BY towns.name ORDER BY resales.price) AS rn,
    COUNT(*) OVER (PARTITION BY towns.name) AS cnt
  FROM resales JOIN towns ON towns.id = resales.town_id
)
SELECT town, AVG(price) AS median_price
FROM ranked
WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
GROUP BY town
ORDER BY median_price DESC;