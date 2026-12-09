SELECT substr(month, 1, 4) AS year, COUNT(*) AS n
FROM resales
GROUP BY year
ORDER BY year;