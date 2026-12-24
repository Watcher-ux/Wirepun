// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
//
// allpackets: run a proof harness, given as an and-inverter graph, for every value of A's bytes.
//
//     allpackets graph.aag graph.map CLOCKS FIXED FREEBITS THREADS [PACKETS] [list]
//
// FIXED is the value of byte 0, FREEBITS the number of free bits that follow it. PACKETS stops early,
// and "list" prints every packet that breaks an assertion. check.py makes the graph and calls this.
//
// How it works:
//  * The circuit is unrolled clock by clock into one long list of AND gates. A gate whose value is the
//    same for every packet is worked out once, here, and gates no assertion depends on are dropped.
//  * The list is then run on 512 packets at a time, one per bit of a 512-bit word.
//  * A register without a reset value starts as "unknown". So each value is two words: "may be 1" and
//    "may be 0", and an unknown has both set. An assertion that MAY be broken counts as broken, so a
//    pass holds for any start-up contents. The price is that it could report a failure that isn't one.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
using std::vector;

typedef uint64_t Word __attribute__((vector_size(64)));          // 512 packets

// A literal is 2 * signal, plus 1 if inverted. Signal 0 is constant false, so literal 0 is false, 1 true.
struct And { int out, a, b; };                                   // out is a signal, a and b are literals
struct Latch { int now, next, reset; };                          // reset: 0, 1, or -1 for none

static void die(const char *why) { fprintf(stderr, "allpackets: %s\n", why); exit(2); }

struct Graph {
    int signals = 0;
    vector<int> inputs, bad;                                     // bad: true when an assertion is broken
    vector<Latch> latches;
    vector<And> ands;

    explicit Graph(const char *path) {
        FILE *f = fopen(path, "r");
        if (!f) die("cannot open the graph");
        char line[256];
        auto next = [&] { if (!fgets(line, sizeof line, f)) die("the graph ends early"); return line; };
        int I = 0, L = 0, O = 0, A = 0, B = 0, C = 0;
        if (sscanf(next(), "aag %d %d %d %d %d %d %d", &signals, &I, &L, &O, &A, &B, &C) < 5) die("not an aag file");
        if (C) die("assumptions in the harness are not supported");
        for (int i = 0; i < I; i++) inputs.push_back(atoi(next()));
        for (int i = 0; i < L; i++) {
            Latch l = {0, 0, 0};
            sscanf(next(), "%d %d %d", &l.now, &l.next, &l.reset);
            if (l.reset > 1) l.reset = -1;
            latches.push_back(l);
        }
        for (int i = 0; i < O; i++) next();
        for (int i = 0; i < B; i++) bad.push_back(atoi(next()));
        for (int i = 0; i < A; i++) {
            int out, a, b;
            if (sscanf(next(), "%d %d %d", &out, &a, &b) != 3) die("bad AND line");
            if (a >= out || b >= out) die("the gates are not in order");
            ands.push_back({out >> 1, a, b});
        }
        fclose(f);
    }
};

// Which bit of A's bytes (the harness input xa) each input of the graph is; -1 for any other input.
static vector<int> packet_bits(const char *path, size_t inputs) {
    vector<int> bit(inputs, -1);
    FILE *f = fopen(path, "r");
    if (!f) die("cannot open the map");
    char line[256], name[200];
    size_t k;
    int b, found = 0;
    while (fgets(line, sizeof line, f))
        if (sscanf(line, "input %zu %d %199s", &k, &b, name) == 3 && !strcmp(name, "xa") && k < inputs) bit[k] = b, found++;
    fclose(f);
    if (found != 32) die("the harness must have a 32-bit input xa");
    return bit;
}

struct Unrolled {
    int signals = 1;
    vector<int> free_bit;                                        // signal of each free bit of the packet
    vector<int> unknown;                                         // registers without a reset value
    vector<And> ands;
    vector<int> bad;                                             // literals

    Unrolled(const Graph &g, const vector<int> &bit_of, int clocks, int fixed, int nfree) {
        vector<int> value(g.signals + 1, 0);                     // literal that each signal of g has now
        auto lit = [&](int l) { return value[l >> 1] ^ (l & 1); };
        for (int i = 0; i < nfree; i++) free_bit.push_back(signals++);
        for (const Latch &l : g.latches) {
            if (l.reset < 0) unknown.push_back(signals++);
            value[l.now >> 1] = l.reset < 0 ? 2 * unknown.back() : l.reset;
        }
        vector<int> after(g.latches.size());
        for (int t = 0; t < clocks; t++) {
            for (size_t i = 0; i < g.inputs.size(); i++) {
                int b = bit_of[i];
                value[g.inputs[i] >> 1] = b < 0 ? 0 : b < 8 ? fixed >> b & 1 : b - 8 < nfree ? 2 * free_bit[b - 8] : 0;
            }
            for (const And &n : g.ands) {
                int a = lit(n.a), b = lit(n.b), r;
                if (a == 0 || b == 0 || a == (b ^ 1)) r = 0;
                else if (a == 1 || a == b) r = b;
                else if (b == 1) r = a;
                else { ands.push_back({signals, a, b}); r = 2 * signals++; }
                value[n.out] = r;
            }
            for (int l : g.bad) {
                if (lit(l) == 1) {
                    printf("an assertion is broken for every packet, at clock %d\n", t);
                    exit(1);
                }
                if (lit(l)) bad.push_back(lit(l));
            }
            for (size_t i = 0; i < after.size(); i++) after[i] = lit(g.latches[i].next);
            for (size_t i = 0; i < after.size(); i++) value[g.latches[i].now >> 1] = after[i];
        }
    }
};

// The unrolled gates that matter, in order, each with a place in memory for its result. A place is used
// again once its value has been read for the last time, so the whole run fits in the processor's cache.
struct Plan {
    enum { BAD_IF_1 = 1, BAD_IF_0 = 2 };
    struct Step { int out, a, b, bad; };                         // out is a place, a and b are 2 * place + inverted
    vector<Step> steps;
    vector<int> free_place, unknown_place;                       // -1: no assertion depends on it
    int places = 1;                                              // place 0 is constant false

    explicit Plan(const Unrolled &u) {
        vector<char> needed(u.signals, 0), bad(u.signals, 0);
        for (int l : u.bad) needed[l >> 1] = 1, bad[l >> 1] |= l & 1 ? BAD_IF_0 : BAD_IF_1;
        for (int s : u.free_bit) if (bad[s]) die("an assertion that is just an input bit is not supported");
        for (int s : u.unknown) if (bad[s]) die("an assertion that is just a start-up value is not supported");
        vector<And> kept;
        for (size_t i = u.ands.size(); i--;)
            if (needed[u.ands[i].out]) {
                needed[u.ands[i].a >> 1] = needed[u.ands[i].b >> 1] = 1;
                kept.push_back(u.ands[i]);
            }
        std::reverse(kept.begin(), kept.end());
        vector<int> last_use(u.signals, -1), place(u.signals, -1), unused;
        for (size_t i = 0; i < kept.size(); i++) last_use[kept[i].a >> 1] = last_use[kept[i].b >> 1] = i;
        auto take = [&] {
            if (unused.empty()) return places++;
            int p = unused.back();
            unused.pop_back();
            return p;
        };
        place[0] = 0;
        for (int s : u.free_bit) free_place.push_back(needed[s] ? place[s] = take() : -1);
        for (int s : u.unknown) unknown_place.push_back(needed[s] ? place[s] = take() : -1);
        for (size_t i = 0; i < kept.size(); i++) {
            const And &n = kept[i];
            int a = n.a >> 1, b = n.b >> 1;
            Step s = {0, 2 * place[a] | (n.a & 1), 2 * place[b] | (n.b & 1), bad[n.out]};
            if (last_use[a] == (int)i) unused.push_back(place[a]);
            if (b != a && last_use[b] == (int)i) unused.push_back(place[b]);
            s.out = place[n.out] = take();
            if (last_use[n.out] < 0) unused.push_back(s.out);    // only an assertion looks at it: used below, at once
            steps.push_back(s);
        }
    }

    // Packets 512 * batch to 512 * batch + 511. Returns a 1 for each that may break an assertion.
    Word run(long batch, Word *w) const {
        static const uint64_t count[6] = {0xAAAAAAAAAAAAAAAA, 0xCCCCCCCCCCCCCCCC, 0xF0F0F0F0F0F0F0F0,
                                          0xFF00FF00FF00FF00, 0xFFFF0000FFFF0000, 0xFFFFFFFF00000000};
        const Word none{}, all = ~none;
        // w[2p] is "may be 1" and w[2p + 1] "may be 0". Read through an inverted literal they swap.
        w[0] = none, w[1] = all;
        for (int p : unknown_place) if (p >= 0) w[2 * p] = w[2 * p + 1] = all;
        for (size_t i = 0; i < free_place.size(); i++) {
            Word x;
            for (int k = 0; k < 8; k++)
                x[k] = i < 6 ? count[i] : i < 9 ? -(uint64_t)(k >> (i - 6) & 1) : -(uint64_t)(batch >> (i - 9) & 1);
            if (free_place[i] >= 0) w[2 * free_place[i]] = x, w[2 * free_place[i] + 1] = ~x;
        }
        Word broken = none;
        for (const Step &s : steps) {
            Word one = w[s.a] & w[s.b], zero = w[s.a ^ 1] | w[s.b ^ 1];
            w[2 * s.out] = one, w[2 * s.out + 1] = zero;
            if (s.bad & BAD_IF_1) broken |= one;
            if (s.bad & BAD_IF_0) broken |= zero;
        }
        return broken;
    }
};

int main(int argc, char **argv) {
    if (argc < 7) die("arguments: graph.aag graph.map CLOCKS FIXED FREEBITS THREADS [PACKETS] [list]");
    int clocks = atoi(argv[3]), fixed = atoi(argv[4]), nfree = atoi(argv[5]), threads = atoi(argv[6]);
    if (nfree < 9 || nfree > 24) die("9 to 24 free bits");
    long packets = argc > 7 ? atol(argv[7]) : 1L << nfree;
    bool list = argc > 8 && !strcmp(argv[8], "list");
    if (packets < 512 || packets > 1L << nfree || packets % 512) die("PACKETS must be a multiple of 512");

    Graph g(argv[1]);
    Unrolled u(g, packet_bits(argv[2], g.inputs.size()), clocks, fixed, nfree);
    Plan plan(u);
    printf("%d clocks, %zu gate steps depend on the packet, %zu assertion checks do\n", clocks, plan.steps.size(), u.bad.size());
    fflush(stdout);

    std::atomic<long> next_batch(0), broken(0);
    std::mutex printing;
    auto start = std::chrono::steady_clock::now();
    vector<std::thread> pool;
    for (int t = 0; t < threads; t++)
        pool.emplace_back([&] {
            Word *w = (Word *)aligned_alloc(64, 128L * plan.places);
            for (long b; (b = next_batch++) < packets / 512;) {
                Word r = plan.run(b, w);
                for (int k = 0; k < 8; k++) {
                    broken += __builtin_popcountll(r[k]);
                    if (list && r[k]) {
                        std::lock_guard<std::mutex> hold(printing);
                        for (int i = 0; i < 64; i++) if (r[k] >> i & 1) printf("broken: %06lx\n", 512 * b + 64 * k + i);
                    }
                }
            }
            free(w);
        });
    for (auto &t : pool) t.join();
    double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    printf("%ld of %ld packets run in %.0f s: %ld break an assertion\n", packets, 1L << nfree, seconds, broken.load());
    return broken ? 1 : 0;
}
