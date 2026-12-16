# Build log

Built from scratch in one session from the competition brief/rules and
the three public examples only. Local machine: Python 3.12.3 (grader
runs 3.13; relative comparisons only). Time cap per test: 0.75 s
including interpreter start. Synthetic loads mirror the described
hidden tests: 30k-80k roads per test across chain+shortcuts, dense
parallel roads, zero-weight, grid, sparse 32-map, long-road,
separate-parts and largest-map shapes (`test.py --bench`).

## Round 1: correct baseline

Plain multi-source Dijkstra: `map(int, data.split())` parse, adjacency
as lists of `(target, weight)` tuples built by an index loop over the
integer list, `heapq` tuple entries `(distance, node)`, stale-entry
skip, early stop when all nodes settle, final `count`/`sum` scan.

- Public examples: 3/3 byte-identical.
- Boundary cases (single node, M=0, all hubs, self-loops only, all
  zero weight, parallel roads, unreachable, max weight, 5000-node chain
  with distances past 2^32 and sum past 1e13, zero cycle, 32 maps):
  12/12 vs independent Bellman-Ford.
- Fuzz vs Bellman-Ford: 3000 multi-map inputs (zero / small / huge /
  dense-parallel / general weights), all passed.
- Whole-process timing (min of 5, startup included): 58-113 ms across
  the 9 synthetic loads; worst chain+shortcuts 109 ms.

## Round 2: measured variants

In-process `solve()` timings, min of 7-9 runs per load, 9 loads;
variants checked to produce identical output on every load.

Adopted:
- Packed integer edges `(w << 13) | v` and packed heap entries
  `(d << 13) | u` instead of tuples: tuple/tuple total 477 ms vs
  packed/packed 408 ms over the 9 loads. Tuple edges with packed heap
  (459 ms) and packed edges with tuple heap (420 ms) both worse.
- Adjacency built by zipping three strided slices
  `ints[p:end:3]` etc. instead of an index loop: 408 vs 433 ms.
- Accumulate reachable count and distance sum as nodes settle instead
  of a final `count`/`sum` scan: 403 vs 408 ms.
- Dense-map parallel-road collapse: when `m > n*n`, keep only the
  minimum road per ordered pair via a matrix before Dijkstra.
  Dense 40-node/20000-road load: 42.6 -> 31.6 ms; no effect elsewhere
  (threshold never triggers). A dict-based collapse with a looser
  threshold (`m > 4n`, `n <= 400`) hurt the 300-node dense load
  (30.5 -> 39.5 ms), so the strict matrix threshold was kept.
- Trivial maps answered directly (`m == 0` -> `s 0`; every node a hub
  -> `n 0`), skipping adjacency construction.
- `from _heapq import heappush, heappop` instead of `import heapq`:
  avoids compiling `heapq.py` each run in the read-only sandbox
  (rules put that at ~10 ms); `_heapq` is the C module heapq wraps.
- Local aliases for `heappush`/`heappop` inside `solve()`.

Rejected after measurement:
- Dial bucket queue for small weights (circular buckets, used when
  max weight <= 8, detected via C-speed `max()` on the weight slice):
  zero-weight load 45.6 vs 45.3 ms for the packed heap; no gain, more
  code and a correctness edge around bucket wrap. Dropped.
- Flat CSR adjacency via packing all roads into ints, `sort()`, and
  per-node ranges: 51-92 ms per load vs 23-71 ms; much worse.
- Parsing via `data.decode().split()`: ~1-2 ms/load worse than bytes.
  Parsing via `eval` of a comma-joined tuple literal: 225 ms vs
  18 ms for `map(int, data.split())` on the largest load. Both dropped.
- Pre-extracted `append` method list for adjacency building:
  399 vs 375 ms total. Dropped.
- `INF` as float infinity or 2^40 instead of 2^62: within noise,
  slightly worse totals (378 vs 375 ms). Kept 2^62.
- Header unpack via slice `ints[p:p+3]`: within noise, slightly worse.
  Kept direct indexing.

## Final verification

- Public examples ex1-brief / ex2-edges / p1-practice: byte-identical,
  whole-process 29 / 34 / 86 ms.
- Boundary 12/12; fuzz 3000 + dense-collapse fuzz 400 in `test.py`,
  plus extra seeds run once (1500 general + 200 dense): all passed
  against the independent Bellman-Ford. Total shipped checks: 3415.
- Whole-process timing on synthetic loads (min/median of 5, startup
  included), final code:

  | load | roads | min | median |
  | --- | ---: | ---: | ---: |
  | largest 5000/25000 + 4800/24000 | 49000 | 90 ms | 92 ms |
  | dense 300/25000 x2 | 45000 | 68 ms | 69 ms |
  | dense 40/20000 x3 | 60000 | 62 ms | 63 ms |
  | zero-weight 2000/20000 x3 | 60000 | 82 ms | 84 ms |
  | chain+shortcuts 4000 x3 | 59997 | 100 ms | 101 ms |
  | grid 70x70 x3 | 57960 | 89 ms | 91 ms |
  | sparse 32 maps 800/900 | 28800 | 57 ms | 58 ms |
  | long roads 5000/20000 x2 | 40000 | 74 ms | 78 ms |
  | separate parts 4000/24000 x2 | 48000 | 70 ms | 71 ms |

  Worst load ~0.10 s locally, far under the 0.75 s cap even allowing
  for slower grader hardware. Parsing is the largest single cost
  (~18 ms of the largest load in-process); no faster stdlib parse was
  found.
- Deterministic: repeated runs byte-identical (bench asserts equality
  with the in-process result on every repetition).
- Repository well under 1 MiB; imports are only `os` (already loaded by
  the interpreter) and `_heapq`.
