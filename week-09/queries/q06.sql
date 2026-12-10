SELECT ROUND(100.0 * COUNT(block_id) / COUNT(*), 2) AS match_pct
FROM resales;