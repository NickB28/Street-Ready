SELECT towns.name, COUNT(*) AS n
FROM resales JOIN towns ON towns.id = resales.town_id
WHERE flat_type = '4 ROOM' AND month LIKE '2025%'
GROUP BY towns.name
ORDER BY n DESC
LIMIT 5;