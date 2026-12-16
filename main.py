"""Fastest multi-source Dijkstra over up to 32 road maps.

Reads the single /input/<id>.in file (MAKEFUN_INPUT_DIR overrides the
directory for local grading), writes one "reachable sum" line per map to
/output/<id>.out (MAKEFUN_OUTPUT_DIR likewise).  Standard library only.

Speed choices, each measured against the plainer alternative (BUILD_LOG.md):
- All integers parsed at once with map(int, data.split()).
- Edges stored packed in one int, (weight << 13) | target, in per-node
  lists built from three strided slices of the integer list zipped
  together (node ids are < 5000 < 2**13).
- Heap entries packed the same way, (distance << 13) | node, so the C
  heap compares plain ints and no tuples are allocated per push.
  _heapq is imported directly: importing heapq would compile heapq.py
  on every run in the read-only sandbox.
- One Dijkstra seeded with all hubs at once; stale heap entries are
  skipped by comparing against dist[], and the search stops as soon as
  every node is settled.  Reachable count and distance sum are
  accumulated as nodes settle, so no final scan is needed.
- Very dense maps (more roads than node pairs) first collapse parallel
  roads through a min-weight matrix, so Dijkstra relaxes at most one
  road per ordered pair instead of every parallel copy.
- Maps with no roads, or with every node a hub, are answered directly.
"""
import os
from _heapq import heappop, heappush

INF = 1 << 62


def solve(data):
    ints = list(map(int, data.split()))
    push = heappush
    pop = heappop
    p = 1
    out = []
    for _ in range(ints[0]):
        n, m, s = ints[p], ints[p + 1], ints[p + 2]
        p += 3
        hubs = ints[p:p + s]
        p += s
        end = p + 3 * m
        if m == 0 or s == n:
            p = end
            out.append("%d 0" % (s if m == 0 else n))
            continue
        adj = [[] for _ in range(n)]
        if m > n * n:
            rows = [[INF] * n for _ in range(n)]
            for u, v, w in zip(ints[p:end:3], ints[p + 1:end:3],
                               ints[p + 2:end:3]):
                if w < rows[u][v]:
                    rows[u][v] = w
            for u in range(n):
                adj[u] = [(w << 13) | v for v, w in enumerate(rows[u])
                          if w < INF]
        else:
            for u, v, w in zip(ints[p:end:3], ints[p + 1:end:3],
                               ints[p + 2:end:3]):
                adj[u].append((w << 13) | v)
        p = end
        dist = [INF] * n
        heap = []
        for h in hubs:
            dist[h] = 0
            push(heap, h)
        cnt = 0
        tot = 0
        while heap:
            e = pop(heap)
            d = e >> 13
            u = e & 8191
            if d != dist[u]:
                continue
            cnt += 1
            tot += d
            if cnt == n:
                break
            for e in adj[u]:
                v = e & 8191
                nd = d + (e >> 13)
                if nd < dist[v]:
                    dist[v] = nd
                    push(heap, (nd << 13) | v)
        out.append("%d %d" % (cnt, tot))
    return "\n".join(out) + "\n"


def main():
    indir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    name = [x for x in os.listdir(indir) if x.endswith(".in")][0]
    with open(indir + "/" + name, "rb") as f:
        data = f.read()
    with open(outdir + "/" + name[:-3] + ".out", "w") as f:
        f.write(solve(data))


if __name__ == "__main__":
    main()
