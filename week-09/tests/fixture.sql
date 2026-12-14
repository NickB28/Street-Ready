INSERT INTO towns (id, name) VALUES (1, 'ANG MO KIO'), (2, 'BEDOK'), (3, 'CLEMENTI');

INSERT INTO blocks (id, town_id, block, street, max_floor_lvl, year_completed, contract_town) VALUES
  (1, 1, '101', 'AMK AVE 1', 12, 1980, 'ANG MO KIO'),
  (2, 2, '202', 'BEDOK ST 2', 10, 1990, 'BEDOK'),
  (3, 3, '303', 'CLEM RD 3', 25, 2015, 'CLEMENTI');

INSERT INTO resales (id, town_id, block_id, month, flat_type, storey_min, storey_max, floor_area_sqm, flat_model, lease_commence_year, remaining_lease_months, price) VALUES
  (1, 1, 1, '2017-03', '4 ROOM', 1, 3, 90.0, 'Improved', 1980, 700, 400000),
  (2, 1, 1, '2017-07', '3 ROOM', 4, 6, 70.0, 'Improved', 1980, 700, 300000),
  (3, 2, 2, '2018-02', '4 ROOM', 7, 9, 95.0, 'Model A', 1990, 800, 500000),
  (4, 2, 2, '2018-09', '5 ROOM', 10, 12, 120.0, 'Improved', 1990, 800, 1000000),
  (5, 3, 3, '2018-11', '4 ROOM', 13, 15, 100.0, 'Model A', 2015, 1100, 1200000),
  (6, 3, 3, '2019-01', '4 ROOM', 16, 18, 100.0, 'Model A', 2015, 1100, 1000000),
  (7, 1, 1, '2019-05', '4 ROOM', 1, 3, 90.0, 'Improved', 1980, 700, 450000),
  (8, 2, NULL, '2019-08', '3 ROOM', 1, 3, 65.0, 'Improved', 1990, 800, 350000),
  (9, 3, 3, '2019-12', '5 ROOM', 19, 21, 110.0, 'Model A', 2015, 1100, 1500000),
  (10, 1, 1, '2020-04', '4 ROOM', 4, 6, 90.0, 'Improved', 1980, 700, 480000),
  (11, 2, 2, '2020-06', '4 ROOM', 1, 3, 95.0, 'Model A', 1990, 800, 520000),
  (12, 3, 3, '2020-10', '3 ROOM', 7, 9, 70.0, 'Improved', 2015, 1100, 800000),
    (13, 1, 1, '2019-06', '4 ROOM', 1, 3, 90.0, 'Improved', 1980, 700, 460000);