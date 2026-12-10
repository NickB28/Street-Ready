WITH ranked AS (
  SELECT towns.name AS town, resales.month, resales.flat_type, resales.price,
    RANK() OVER (PARTITION BY towns.name ORDER BY resales.price DESC) AS rnk
  FROM resales JOIN towns ON towns.id = resales.town_id
  WHERE resales.month LIKE '2025%'
)
SELECT town, month, flat_type, price, rnk
FROM ranked
WHERE rnk <= 3
ORDER BY town, rnk;