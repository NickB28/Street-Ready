SELECT CASE
  WHEN blocks.max_floor_lvl <= 5 THEN '1: 1-5 floors'
  WHEN blocks.max_floor_lvl <= 10 THEN '2: 6-10 floors'
  WHEN blocks.max_floor_lvl <= 20 THEN '3: 11-20 floors'
  ELSE '4: 21+ floors' END AS band,
  COUNT(*) AS n, ROUND(AVG(resales.price / resales.floor_area_sqm)) AS avg_psm
FROM resales JOIN blocks ON blocks.id = resales.block_id
GROUP BY band ORDER BY band;