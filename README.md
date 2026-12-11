# Shortest Path Blitz v3: Fastest Solver Wins

[![make.fun](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![rank](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/hioraeriska/shortest-path-blitz-v3/rank.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)
[![reward](https://make.fun/badge/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6/hioraeriska/shortest-path-blitz-v3/reward.svg)](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6)

Entry for the [Shortest Path Blitz](https://make.fun/bounty/u-hamsyh-shortest-path-blitz-fastest-solver-wins-2c8a95d6) bounty on make.fun — a Python 3.13 program answering single-source shortest-path queries on large sparse directed graphs with non-negative integer edge weights. v3 is a fresh rewrite of the v2 solver: same exact answers, less CPU time at every stage (startup, parsing, search, teardown).

## How it works

`main.py` reads one case from `/input/<id>.in` (`MAKEFUN_INPUT_DIR`, default `/input`) and writes one answer line per query to `/output/<id>.out` (`MAKEFUN_OUTPUT_DIR`, default `/output`). Unreachable targets answer `-1`; a query to its own node answers `0`. All arithmetic is exact integer arithmetic — answers can pass 2^53 and no float ever appears.

- **Teardown**: once the output file is written and closed, the program exits via `os._exit(0)`, skipping interpreter shutdown (module cleanup and GC of the whole graph), which the null-entry control does not skip.
- **Imports**: only `os` up front. `_heapq` loads on first use, `_json` only for large inputs, `sys` only on the stdin fallback path. A no-edge test imports nothing beyond `os`.
- **Parsing**: for large inputs the separators are translated to commas and the C scanner behind the `json` module reads the case as one integer array (~40% faster than `map(int, data.split())` on the practice case; `_json` imports in well under a millisecond, unlike `json`). Small inputs keep the split path.
- **Adjacency** is flat — `adj[u]` is `[w0, v0, w1, v1, ...]` — so building it allocates no per-edge tuple and walking it needs no tuple unpacking.
- **Grouping**: queries group by source as plain `(target, index)` lists. Sources with few distinct targets (≤ 64) run an early-exit search that stops when they are all settled; the rest run to exhaustion and answer repeats from the same distance array.
- **Search**: Dijkstra over packed integer heap keys `(distance << 15) | node`. A settled node with a single out-edge is followed inline instead of push/pop per hop, and a relaxed node with no out-edges is not pushed unless it is a wanted target. When every weight is tiny (max ≤ 7), a circular Dial bucket queue replaces the heap.
- **Distances** live in one shared list with `None` as the unseen sentinel; each search records the nodes it touched and exactly those are reset, so a source with a tiny reach never pays an O(N) clear.

## Verification

- All 4 public examples match the reference output byte for byte.
- 600 randomized fuzz cases (zero weights, weights to 10^12, repeats, s == t, unreachable, Dial-range weights) plus large cases on the `_json` parse path, all against the v2 solver: **0 mismatches**.
- Determinism and paired subprocess benchmarks against v2 are recorded in the builder handoff.
