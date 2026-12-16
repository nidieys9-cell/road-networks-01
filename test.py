#!/usr/bin/env python3
"""Correctness tests (public examples, boundary cases, fuzz vs Bellman-Ford)
and, with --bench, whole-process timing on synthetic hidden-style loads."""
import os
import random
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from main import solve  # noqa: E402

KIT_EXAMPLES = os.path.join(
    HERE, "..", "road-networks-01-kit",
    "u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5-kit",
    "examples")


def encode(maps):
    lines = [str(len(maps))]
    for n, hubs, edges in maps:
        lines.append("%d %d %d" % (n, len(edges), len(hubs)))
        lines.append(" ".join(map(str, hubs)))
        lines += ["%d %d %d" % e for e in edges]
    return ("\n".join(lines) + "\n").encode()


def reference(maps):
    """Independent multi-source Bellman-Ford."""
    out = []
    for n, hubs, edges in maps:
        dist = [None] * n
        for h in hubs:
            dist[h] = 0
        for _ in range(n):
            changed = False
            for u, v, w in edges:
                if dist[u] is not None and (dist[v] is None or dist[u] + w < dist[v]):
                    dist[v] = dist[u] + w
                    changed = True
            if not changed:
                break
        reach = [d for d in dist if d is not None]
        out.append("%d %d" % (len(reach), sum(reach)))
    return "\n".join(out) + "\n"


def run_process(data, name="case"):
    with tempfile.TemporaryDirectory() as td:
        ind, outd = os.path.join(td, "in"), os.path.join(td, "out")
        os.mkdir(ind)
        os.mkdir(outd)
        with open(os.path.join(ind, name + ".in"), "wb") as f:
            f.write(data)
        env = dict(os.environ, MAKEFUN_INPUT_DIR=ind, MAKEFUN_OUTPUT_DIR=outd)
        t0 = time.perf_counter()
        subprocess.run([sys.executable, "-P", "-s", os.path.join(HERE, "main.py")],
                       env=env, check=True, stdin=subprocess.DEVNULL)
        dt = time.perf_counter() - t0
        with open(os.path.join(outd, name + ".out"), "rb") as f:
            return f.read(), dt


def check_examples():
    n = 0
    for name in ("ex1-brief", "ex2-edges", "p1-practice"):
        with open(os.path.join(KIT_EXAMPLES, "input", name + ".in"), "rb") as f:
            data = f.read()
        with open(os.path.join(KIT_EXAMPLES, "reference", name + ".out"), "rb") as f:
            want = f.read()
        got, dt = run_process(data, name)
        assert got == want, (name, got, want)
        print("example %-12s byte-identical  %.0f ms" % (name, dt * 1000))
        n += 1
    return n


def check_boundary():
    cases = [
        [(1, [0], [])],                                        # single node
        [(5, [2], [])],                                        # M = 0
        [(4, [0, 1, 2, 3], [(0, 1, 7), (1, 2, 7)])],          # every node a hub
        [(3, [0], [(0, 0, 5), (1, 1, 0), (2, 2, 9)])],        # self loops only
        [(3, [0], [(0, 1, 0), (1, 2, 0), (0, 2, 0)])],        # all zero weight
        [(3, [0], [(0, 1, 10), (0, 1, 3), (0, 1, 8), (1, 2, 1)])],  # parallel
        [(4, [3], [(0, 1, 1), (1, 2, 1)])],                   # hub isolated, unreachable
        [(2, [0], [(0, 1, 1000000), (1, 0, 1000000)])],       # max weight, two-way
        # long chain, distances past 2^32, sum past 1e13
        [(5000, [0], [(i, i + 1, 1000000) for i in range(4999)])],
        [(3, [0, 2], [(0, 1, 5), (2, 1, 6), (1, 0, 1)])],    # nearer hub wins
        [(6, [5], [(5, 4, 0), (4, 3, 0), (3, 4, 0), (3, 2, 4),
                    (2, 1, 0), (1, 0, 0), (0, 5, 100)])],     # zero cycle
    ]
    # 32 maps at once, mixed
    cases.append([(i + 1, [0], [(j, j + 1, j) for j in range(i)])
                  for i in range(32)])
    for maps in cases:
        got = solve(encode(maps))
        want = reference(maps)
        assert got == want, (maps, got, want)
    print("boundary cases: %d passed" % len(cases))
    return len(cases)


def check_fuzz(trials=3000, seed=20261216):
    rng = random.Random(seed)
    for t in range(trials):
        maps = []
        for _ in range(rng.randint(1, 4)):
            n = rng.randint(1, 40)
            s = rng.randint(1, min(10, n))
            hubs = rng.sample(range(n), s)
            m = rng.randint(0, 160)
            style = rng.randrange(5)
            edges = []
            for _ in range(m):
                u, v = rng.randrange(n), rng.randrange(n)
                if style == 0:
                    w = 0
                elif style == 1:
                    w = rng.randint(0, 5)
                elif style == 2:
                    w = rng.randint(700000, 1000000)
                elif style == 3:      # dense parallels among few nodes
                    u, v = rng.randrange(min(n, 4)), rng.randrange(min(n, 4))
                    w = rng.randint(0, 50)
                else:
                    w = rng.randint(0, 1000000)
                edges.append((u, v, w))
            maps.append((n, hubs, edges))
        got = solve(encode(maps))
        want = reference(maps)
        assert got == want, (t, maps, got, want)
    print("fuzz: %d multi-map inputs passed" % trials)
    return trials


def check_dense_fuzz(trials=400, seed=4242):
    """Small node counts with far more roads than node pairs, exercising
    the parallel-road collapsing path."""
    rng = random.Random(seed)
    for t in range(trials):
        n = rng.randint(2, 30)
        hubs = rng.sample(range(n), rng.randint(1, min(10, n)))
        edges = [(rng.randrange(n), rng.randrange(n),
                  rng.choice((0, rng.randint(0, 5), rng.randint(0, 1000000))))
                 for _ in range(rng.randint(n * n + 1, 3000))]
        maps = [(n, hubs, edges)]
        got = solve(encode(maps))
        want = reference(maps)
        assert got == want, (t, maps, got, want)
    print("dense fuzz: %d inputs passed" % trials)
    return trials


# ---------------- benchmarks (synthetic, hidden-style) ----------------

def gen_random(rng, n, m, wmax=1000000):
    return [(rng.randrange(n), rng.randrange(n), rng.randint(0, wmax))
            for _ in range(m)]


def workloads():
    rng = random.Random(99)
    w = {}
    w["largest 5000/25000 + 4800/24000"] = [
        (5000, list(range(10)), gen_random(rng, 5000, 25000)),
        (4800, list(range(10)), gen_random(rng, 4800, 24000))]
    w["dense 300/25000 x2"] = [(300, [0], gen_random(rng, 300, 25000)),
                               (250, [1], gen_random(rng, 250, 20000))]
    w["dense 40/20000 x3"] = [(40, [0], gen_random(rng, 40, 20000))
                              for _ in range(3)]
    zero = [(rng.randrange(2000), rng.randrange(2000),
             0 if rng.random() < 0.8 else rng.randint(1, 5))
            for _ in range(20000)]
    w["zero-weight 2000/20000 x3"] = [(2000, [0, 5], zero) for _ in range(3)]

    def chain(n):
        e = [(i, i + 1, rng.randint(1, 100)) for i in range(n - 1)]
        for _ in range(4 * n):
            i = rng.randrange(n)
            e.append((i, min(n - 1, i + rng.randint(1, 500)),
                      rng.randint(1, 5000)))
        rng.shuffle(e)
        return e
    w["chain+shortcuts 4000 x3"] = [(4000, [0, 1, 2], chain(4000))
                                    for _ in range(3)]

    def grid(r, c):
        e = []
        for i in range(r):
            for j in range(c):
                u = i * c + j
                if j + 1 < c:
                    e += [(u, u + 1, rng.randint(1, 100)),
                          (u + 1, u, rng.randint(1, 100))]
                if i + 1 < r:
                    e += [(u, u + c, rng.randint(1, 100)),
                          (u + c, u, rng.randint(1, 100))]
        rng.shuffle(e)
        return e
    w["grid 70x70 x3"] = [(4900, [0], grid(70, 70)) for _ in range(3)]
    w["sparse 32 maps 800/900"] = [(800, [0], gen_random(rng, 800, 900))
                                   for _ in range(32)]
    w["long roads 5000/20000 x2"] = [
        (5000, [0], [(rng.randrange(5000), rng.randrange(5000),
                      rng.randint(700000, 1000000)) for _ in range(20000)])
        for _ in range(2)]
    # separate parts, most unreachable
    parts = []
    for base in range(0, 4000, 1000):
        parts += [(base + rng.randrange(1000), base + rng.randrange(1000),
                   rng.randint(0, 1000)) for _ in range(6000)]
    w["separate parts 4000/24000 x2"] = [(4000, [0], parts) for _ in range(2)]
    return w


def bench(reps=5):
    for name, maps in workloads().items():
        data = encode(maps)
        want = solve(data).encode()
        times = []
        for _ in range(reps):
            got, dt = run_process(data, "bench")
            assert got == want, name
            times.append(dt)
        times.sort()
        print("%-38s roads=%6d  min %6.1f ms  median %6.1f ms"
              % (name, sum(len(m[2]) for m in maps),
                 times[0] * 1000, times[len(times) // 2] * 1000))


if __name__ == "__main__":
    total = (check_examples() + check_boundary() + check_fuzz()
             + check_dense_fuzz())
    print("all %d correctness checks passed" % total)
    if "--bench" in sys.argv:
        bench()
