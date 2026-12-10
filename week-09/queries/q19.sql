SELECT town_id, block_id, month, flat_type, storey_min, storey_max, floor_area_sqm,
  flat_model, lease_commence_year, remaining_lease_months, price, COUNT(*) AS copies
FROM resales
GROUP BY town_id, block_id, month, flat_type, storey_min, storey_max, floor_area_sqm,
  flat_model, lease_commence_year, remaining_lease_months, price
HAVING COUNT(*) > 1
ORDER BY copies DESC
LIMIT 10;