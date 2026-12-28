# PERF: keyset pagination on (created_at, id)

`GET /v1/transfers` pages with a cursor, never with `OFFSET`. The cursor holds the
`(created_at, id)` of the last row on the previous page, and the next page asks for rows strictly
older than that:

```sql
SELECT * FROM transfers
WHERE (created_at, id) < (:cursor_time, :cursor_id)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

`id` is in the key because two transfers can share the same `created_at`. Without it, a page
boundary could land between them and one would be skipped or shown twice.

Indexes (migration 0001):

- `ix_transfers_created_at_id` on `(created_at DESC, id DESC)`
- `ix_transfers_status_created_at_id` on `(status, created_at DESC, id DESC)`, for `?status=`

## Test data

200,000 transfers, 10 seconds apart, spread over the five statuses. Postgres 16.16, run by Claude in
its own workspace (not on Nick's laptop), on a
single small test machine, `EXPLAIN (ANALYZE, BUFFERS)`, after `ANALYZE`. The timings are from
one run and will differ on other machines. What matters is the shape: rows read, buffers, whether
there is a sort.

## A. OFFSET, deep page (rows 100,000 to 100,019)

```
                                                   QUERY PLAN                                                   
----------------------------------------------------------------------------------------------------------------
 Limit (actual time=17.879..17.883 rows=20 loops=1)
   Buffers: shared hit=2123
   ->  Index Scan using ix_transfers_created_at_id on transfers (actual time=0.036..13.642 rows=100020 loops=1)
         Buffers: shared hit=2123
 Planning:
   Buffers: shared hit=163
 Planning Time: 0.433 ms
 Execution Time: 17.921 ms
(8 rows)
```

Postgres walked **100,020 index entries** (`rows=100020`), threw 100,000 of them away, and kept 20.
2,123 buffers, about 18 ms.

## B. Keyset, same place in the list

```
                                                           QUERY PLAN                                                            
---------------------------------------------------------------------------------------------------------------------------------
 Limit (actual time=0.032..0.036 rows=20 loops=1)
   Buffers: shared hit=4
   ->  Index Scan using ix_transfers_created_at_id on transfers (actual time=0.031..0.034 rows=20 loops=1)
         Index Cond: (ROW(created_at, (id)::text) < ROW('2026-01-12 13:46:40+00'::timestamp with time zone, 'tr_0100000'::text))
         Buffers: shared hit=4
 Planning:
   Buffers: shared hit=161
 Planning Time: 0.365 ms
 Execution Time: 0.066 ms
(9 rows)
```

It jumped straight into the index at the cursor and read **20 entries**. 4 buffers, about 0.07 ms.
The cost no longer grows with how deep the page is.

## C. Keyset with `?status=COMPLETED`

```
                                                           QUERY PLAN                                                            
---------------------------------------------------------------------------------------------------------------------------------
 Limit (actual time=0.030..0.050 rows=20 loops=1)
   Buffers: shared hit=6
   ->  Index Scan using ix_transfers_created_at_id on transfers (actual time=0.029..0.047 rows=20 loops=1)
         Index Cond: (ROW(created_at, (id)::text) < ROW('2026-01-12 13:46:40+00'::timestamp with time zone, 'tr_0100000'::text))
         Filter: ((status)::text = 'COMPLETED'::text)
         Rows Removed by Filter: 78
         Buffers: shared hit=6
 Planning:
   Buffers: shared hit=161
 Planning Time: 0.360 ms
 Execution Time: 0.076 ms
(11 rows)
```

Still an index scan with no sort. It read 98 index entries to find 20 COMPLETED ones (78 removed by
the filter), because one in five rows is COMPLETED in this data.

## D. Keyset with both indexes dropped (what the index buys us)

```
                                                               QUERY PLAN                                                                
-----------------------------------------------------------------------------------------------------------------------------------------
 Limit (actual time=22.518..25.815 rows=20 loops=1)
   Buffers: shared hit=2481
   ->  Gather Merge (actual time=22.517..25.811 rows=20 loops=1)
         Workers Planned: 1
         Workers Launched: 1
         Buffers: shared hit=2481
         ->  Sort (actual time=20.481..20.483 rows=10 loops=2)
               Sort Key: created_at DESC, id DESC
               Sort Method: top-N heapsort  Memory: 30kB
               Buffers: shared hit=2481
               Worker 0:  Sort Method: top-N heapsort  Memory: 30kB
               ->  Parallel Seq Scan on transfers (actual time=0.009..13.107 rows=50000 loops=2)
                     Filter: (ROW(created_at, (id)::text) < ROW('2026-01-12 13:46:40+00'::timestamp with time zone, 'tr_0100000'::text))
                     Rows Removed by Filter: 50000
                     Buffers: shared hit=2465
 Planning:
   Buffers: shared hit=118
 Planning Time: 0.294 ms
 Execution Time: 25.866 ms
(19 rows)
```

Without the index Postgres reads the whole table (100,000 rows per worker) and sorts. About 26 ms
and 2,481 buffers, and it gets worse every time the table grows.

## What the tests prove

- `test_the_page_query_uses_the_index_and_no_sort` runs `EXPLAIN` in CI and fails if the plan has
  a `Sort` or loses the index scan.
- `test_inserting_between_pages_skips_and_repeats_nothing` creates 5, reads a page of 2, inserts 3
  newer transfers, then reads the rest. The reader sees the other 3 original rows exactly once,
  on both backends.

## Limits

- The cursor is only stable because `created_at` and `id` never change after creation. If a row's
  `created_at` could be edited, it could jump across a cursor.
- `?status=` only helps a lot when `ix_transfers_status_created_at_id` is chosen. With very rare
  statuses it is chosen; with common ones Postgres may prefer the plain index (as in C).
