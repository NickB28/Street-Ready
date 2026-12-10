SELECT towns.name, COUNT(*) AS recent_blocks_no_resale
FROM blocks
JOIN towns ON towns.id = blocks.town_id
LEFT JOIN resales ON resales.block_id = blocks.id
WHERE blocks.year_completed >= 2020 AND resales.id IS NULL
GROUP BY towns.name
ORDER BY recent_blocks_no_resale DESC;