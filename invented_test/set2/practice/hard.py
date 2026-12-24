#!/usr/bin/env python3
"""The hardest case the text allows, listening: every edge of the sender exactly 40 ns early or late, clock 0 or 1% off.   LAB_B=... python3 practice/hard.py <number> [messages] [spread]
spread = any: each edge anywhere within 40 ns instead."""
import sys; n, N, any_ = int(sys.argv[1]), int((sys.argv + ["120"])[2]), "any" in sys.argv
import bench2 as b, random


class R(random.Random):
    def uniform(s, a, z): return s.choice((a, z)) if a == -z and not any_ else random.Random.uniform(s, a, z)


rng = R(n); ok = 0
for i in range(N): ok += not b.listen(n, [bytes(rng.randrange(256) for _ in range(rng.randint(1, 16)))], rng, (0.99, 1.01, 1.0)[i % 3], 40)[0]
print("P%02d heard %d/%d, edges %s" % (n, ok, N, "anywhere within 40 ns" if any_ else "all exactly 40 ns off"))
