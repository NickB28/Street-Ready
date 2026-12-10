SELECT CASE
  WHEN blocks.year_completed >= 2010 THEN '1: 2010 or later'
  WHEN blocks.year_completed >= 1990 THEN '2: 1990-2009'
  WHEN blocks.year_completed >= 1970 THEN '3: 1970-1989'
  ELSE '4: before 1970' END AS band,
  COUNT(*) AS n, ROUND(AVG(resales.price)) AS avg_price
FROM resales JOIN blocks ON blocks.id = resales.block_id
GROUP BY band
ORDER BY band;