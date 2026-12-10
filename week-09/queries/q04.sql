SELECT substr(month, 1, 4) AS year, COUNT(*) AS n
FROM resales
WHERE price >= 1000000
GROUP BY year
ORDER BY year;
