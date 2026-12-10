# PERF: do the two indexes help?

## Method
Copied `hdb.db` into memory (the real file is untouched), dropped both indexes, ran two
queries 7 times each and took the median time, then recreated the indexes and repeated.
`EXPLAIN QUERY PLAN` shows how SQLite runs each query. The table has 246,326 rows.

- A: `select count(*), avg(price) from resales where block_id = ?` (one block)
- B: `select count(*), avg(price) from resales where town_id = 1 and month = '2025-06'`

## Results

| Query | Without indexes | Median | With indexes | Median |
|---|---|---|---|---|
| A: one block | `SCAN resales` | 7.15 ms | `SEARCH ... USING INDEX idx_resales_block (block_id=?)` | 0.01 ms |
| B: one town + month | `SCAN resales` | 7.15 ms | `SEARCH ... USING INDEX idx_resales_town_month (town_id=? AND month=?)` | 0.02 ms |

Both queries returned the same answer with and without the indexes
(A: 12 rows, average 824,990.67; B: 89 rows, average 576,295.28), so the indexes
change the speed and not the result.

## Why these two indexes
- `idx_resales_block` on `resales(block_id)`: every join between `resales` and `blocks`
  (match checks, block age, lease queries) looks up resales by block. Without it SQLite
  scans all rows for each lookup.
- `idx_resales_town_month` on `resales(town_id, month)`: many queries filter or group by
  town and month. Town comes first because every such query uses it, and the month
  comes second so the same index also serves a town + month filter.

## Caveats
- Timings are from one machine, from an in-memory copy, so they show the size of the
  difference and not exact numbers. 0.01 ms is close to the timer's resolution.
- I measured two representative queries, not all 20.
- The cost of the indexes is extra disk space and slower loading. For a read-mostly
  dataset that is a good trade.
- The measuring script was written by Claude and I ran it; the numbers above are its
  real output.