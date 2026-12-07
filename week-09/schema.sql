CREATE TABLE towns (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE blocks (
    id INTEGER PRIMARY KEY,
    town_id INTEGER NOT NULL REFERENCES towns(id),
    block TEXT NOT NULL,
    street TEXT NOT NULL,
    max_floor_lvl INTEGER,
    year_completed INTEGER,
UNIQUE (block, street)
);