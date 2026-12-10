SELECT towns.name, resales.month, resales.flat_type, resales.price
FROM resales JOIN towns ON towns.id = resales.town_id
WHERE resales.block_id IS NULL;