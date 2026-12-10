WITH monthly AS (
  SELECT substr(month, 1, 4) AS year, month, COUNT(*) AS n
  FROM resales
  GROUP BY month
)
SELECT year, month, n,
  SUM(n) OVER (PARTITION BY year ORDER BY month) AS running_total
FROM monthly
ORDER BY month;