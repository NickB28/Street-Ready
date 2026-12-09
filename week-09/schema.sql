CREATE TABLE towns (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE blocks (
    id INTEGER PRIMARY KEY,
    town_id INTEGER REFERENCES towns(id),
    block TEXT NOT NULL,
    street TEXT NOT NULL,
    max_floor_lvl INTEGER,
    year_completed INTEGER,
    contract_town TEXT,
UNIQUE (block, street)
);

CREATE TABLE resales (
    id INTEGER PRIMARY KEY,
    town_id INTEGER NOT NULL REFERENCES towns(id),
    block_id INTEGER REFERENCES blocks(id),
    month TEXT NOT NULL,
    flat_type TEXT NOT NULL,
    storey_min INTEGER,
    storey_max INTEGER,
    floor_area_sqm REAL NOT NULL,
    flat_model TEXT,
    lease_commence_year INTEGER,
    remaining_lease_months INTEGER,
    price INTEGER NOT NULL CHECK (price > 0)
);