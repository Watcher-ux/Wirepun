// The whole chip (tt_um_watcher_protoemu_b), driven only through its pins, compiled by Verilator.
// From blind_test/judge/sim.cc, plus: two chips can share wires, each on its own clock (chip_pair).
#include "Vchip.h"
#include "verilated.h"
#include <cstdint>
#include <vector>
#include <deque>
double sc_time_stamp() { return 0; }
// The other side as a table of events: each happens a given time after another one. mine = driven from here, else watched for on the wire.
struct Pe { int mine, ref; double dt, jit; int mask, pad, val, vis; double t; int done, sent; };
struct Ev { uint64_t t; uint16_t drv, val; };
struct Sim {
  VerilatedContext ctx; Vchip *c; uint64_t t = 0; uint8_t host = 2;
  uint16_t drv = 0, val = 0; std::deque<Ev> q; std::vector<uint64_t> log; std::vector<uint64_t> own; uint16_t last = 0; uint32_t lown = 0; bool first = true;
  uint64_t clash = 0; uint32_t used = 0;
  std::vector<Pe> pe; double lead = 0;
  Sim *peer = nullptr; int n = 0; uint8_t mine[16], theirs[16]; double now = 0, per = 1;   // pair mode
};
static void sync_peer(Sim *s) {            // take the other chip's pins as the outside
  Sim *p = s->peer; uint8_t oe = p->c->uio_oe, o = p->c->uio_out; uint16_t d = 0, v = 0;
  for (int i = 0; i < s->n; i++) if (oe >> s->theirs[i] & 1) { d |= 1 << s->mine[i]; if (o >> s->theirs[i] & 1) v |= 1 << s->mine[i]; }
  s->drv = d; s->val = v;
}
static uint16_t wires(Sim *s) {
  uint8_t oe = s->c->uio_oe, o = s->c->uio_out, xd = s->drv, xv = s->val, w = 0;
  for (int i = 0; i < 8; i++) {
    bool lo = (oe >> i & 1 && !(o >> i & 1)) || (xd >> i & 1 && !(xv >> i & 1)); if (!lo) w |= 1 << i;
    if ((oe >> i & 1) && (xd >> i & 1) && ((o ^ xv) >> i & 1)) s->clash++;
  }
  uint16_t in = 0; for (int i = 0; i < 4; i++) if (!(s->drv >> (8 + i) & 1) || (s->val >> (8 + i) & 1)) in |= 1 << i;
  return w | in << 8 | (uint16_t)(s->c->uo_out >> 4) << 12;
}
static void partner(Sim *s) {             // s->last = the wires as they were one clock ago
  size_t from = 0; while (from < s->pe.size() && s->pe[from].done && s->pe[from].sent) from++;
  uint32_t held = 0;
  for (size_t i = from; i < s->pe.size() && i < from + 12; i++) { Pe &e = s->pe[i];
    if (!e.done) {
      if (e.mine || !e.vis) { if (e.ref < 0 || s->pe[e.ref].done) { e.t = (e.ref < 0 ? 0 : s->pe[e.ref].t) + e.dt; e.done = 1; if (!e.vis) e.sent = 1; } }
      else if (!(held >> e.pad & 1) && (e.ref < 0 || s->pe[e.ref].done) && (s->last >> e.pad & 1) == e.val) { e.t = (double)s->t - 1; e.done = e.sent = 1; }
      if (!e.mine && !e.done && e.vis) held |= 1u << e.pad;   // one change of a wire at a time
    }
    if (e.mine && e.done && !e.sent && (double)s->t >= e.t + s->lead + e.jit) {
      s->drv |= e.mask; s->val = (s->val & ~e.mask) | (e.val ? e.mask : 0); if (e.mine == 2 && e.val) s->drv &= ~e.mask; e.sent = 1; }
  } }
static uint16_t tick1(Sim *s) {
  if (s->peer) sync_peer(s);
  else { while (!s->q.empty() && s->q.front().t <= s->t) { s->drv = s->q.front().drv; s->val = s->q.front().val; s->q.pop_front(); }
    if (!s->pe.empty()) partner(s); }
  uint16_t w = wires(s);
  s->c->uio_in = w & 255; s->c->ui_in = (w >> 8 & 15) << 4 | s->host;
  s->c->clk = 0; s->c->eval();
  s->used |= s->c->uio_oe | (uint32_t)(0xF0 & ~s->c->uo_out) << 8;
  uint32_t ow = s->c->uio_oe | (uint32_t)s->c->uio_out << 8;
  if (s->first || ow != s->lown) { s->own.push_back(s->t << 16 | ow); s->lown = ow; }
  if (s->first || w != s->last) { s->log.push_back(s->t << 16 | w); s->last = w; s->first = false; }
  s->c->clk = 1; s->c->eval(); s->t++; return w;
}
static uint16_t tick(Sim *s) {             // a paired chip never runs ahead: the other one is brought up to the same time first
  if (s->peer) { while (s->peer->now < s->now) { tick1(s->peer); s->peer->now += s->peer->per; } s->now += s->per; }
  return tick1(s);
}
extern "C" {
void chip_partner(void *p, int n, const int *k, const double *d, double lead) { Sim *s = (Sim *)p; s->pe.clear(); s->lead = lead;   // k: mine, ref, mask, pad, val, vis   d: dt, jitter
  for (int i = 0; i < n; i++) { const int *a = k + 6 * i; Pe e = {a[0], a[1], d[2 * i], d[2 * i + 1], a[2], a[3], a[4], a[5], 0, 0, 0}; if (a[1] < 0) e.dt += (double)s->t; s->pe.push_back(e); } }
int chip_partner_left(void *p) { Sim *s = (Sim *)p; int n = 0; for (auto &e : s->pe) n += !(e.done && e.sent); return n; }
void *chip_new(const char *) { Sim *s = new Sim; s->c = new Vchip(&s->ctx);
  s->c->ena = 1; s->c->rst_n = 0; for (int i = 0; i < 10; i++) tick(s); s->c->rst_n = 1; for (int i = 0; i < 5; i++) tick(s); return s; }
void chip_free(void *p) { Sim *s = (Sim *)p; if (s->peer) s->peer->peer = nullptr; delete s->c; delete s; }
void chip_pair(void *a, void *b, int n, const uint8_t *wa, const uint8_t *wb, double pa, double pb, double phase) {
  Sim *A = (Sim *)a, *B = (Sim *)b; A->peer = B; B->peer = A; A->n = B->n = n; A->per = pa; B->per = pb; A->now = 0; B->now = phase;
  for (int i = 0; i < n; i++) { A->mine[i] = B->theirs[i] = wa[i]; A->theirs[i] = B->mine[i] = wb[i]; } }
uint64_t chip_time(void *p) { return ((Sim *)p)->t; }
uint32_t chip_used(void *p) { return ((Sim *)p)->used; }
uint64_t chip_clash(void *p) { return ((Sim *)p)->clash; }
void chip_event(void *p, uint64_t t, int drv, int val) { ((Sim *)p)->q.push_back({t, (uint16_t)drv, (uint16_t)val}); }
uint64_t chip_run(void *p, uint64_t n, int stop_on_change) { Sim *s = (Sim *)p; uint16_t w0 = s->last;
  uint64_t i = 0; for (; i < n; i++) { uint16_t w = tick(s); if (stop_on_change && w != w0) { i++; break; } } return i; }
void chip_xfer(void *p, const uint8_t *in, uint8_t *out, int n) { Sim *s = (Sim *)p; int H = 4;
  auto w = [&](int k) { for (int i = 0; i < k; i++) tick(s); };
  s->host = 0; w(H);
  for (int b = 0; b < n; b++) { uint8_t r = 0;
    for (int i = 7; i >= 0; i--) { s->host = (in[b] >> i & 1) << 2; w(H); s->host |= 1; r = r << 1 | (s->c->uo_out & 1); w(H); s->host &= ~1; }
    out[b] = r; }
  w(H); s->host = 2; w(H); }
uint64_t chip_log(void *p, uint64_t *out, uint64_t max) { Sim *s = (Sim *)p; uint64_t n = s->log.size(); if (out) for (uint64_t i = 0; i < n && i < max; i++) out[i] = s->log[i]; return n; }
uint64_t chip_own(void *p, uint64_t *out, uint64_t max) { Sim *s = (Sim *)p; uint64_t n = s->own.size(); if (out) for (uint64_t i = 0; i < n && i < max; i++) out[i] = s->own[i]; return n; }
}
