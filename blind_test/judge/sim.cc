// The whole chip (tt_um_watcher_protoemu_b), driven only through its pins, compiled by Verilator.
// The host talks SPI on ui_in[2:0], as on the board. An outside device can pull uio pads low or
// drive them, and drive ui_in[7:4]. Every change of the 16 watched wires is recorded with its clock.
#include "Vchip.h"
#include "verilated.h"
#include <cstdint>
#include <vector>
#include <deque>
double sc_time_stamp() { return 0; }
struct Ev { uint64_t t; uint16_t drv, val; };          // from clock t: which wires the outside drives, and to what
struct Sim {
  VerilatedContext ctx; Vchip *c; uint64_t t = 0; uint8_t host = 2; // CS high
  uint16_t drv = 0, val = 0; std::deque<Ev> q; std::vector<uint64_t> log; uint16_t last = 0; bool first = true;
  uint64_t clash = 0; uint32_t used = 0; uint32_t half = 4; FILE *dump = nullptr;
};
// wires 0-7 = uio pads (pull-ups), 8-11 = ui_in[7:4], 12-15 = uo_out[7:4]
static uint16_t wires(Sim *s) {
  uint8_t oe = s->c->uio_oe, o = s->c->uio_out, xd = s->drv, xv = s->val, w = 0;
  for (int i = 0; i < 8; i++) {
    bool lo = (oe >> i & 1 && !(o >> i & 1)) || (xd >> i & 1 && !(xv >> i & 1)); if (!lo) w |= 1 << i;
    if ((oe >> i & 1) && (xd >> i & 1) && ((o ^ xv) >> i & 1)) s->clash++;   // both push, different levels
  }
  uint16_t in = 0; for (int i = 0; i < 4; i++) if (!(s->drv >> (8 + i) & 1) || (s->val >> (8 + i) & 1)) in |= 1 << i;
  return w | in << 8 | (uint16_t)(s->c->uo_out >> 4) << 12;
}
static uint16_t tick(Sim *s) {
  while (!s->q.empty() && s->q.front().t <= s->t) { s->drv = s->q.front().drv; s->val = s->q.front().val; s->q.pop_front(); }
  uint16_t w = wires(s);
  s->c->uio_in = w & 255; s->c->ui_in = (w >> 8 & 15) << 4 | s->host;
  s->c->clk = 0; s->c->eval();
  if (s->dump) fprintf(s->dump, "%02x%02x%02x%02x%02x\n", s->c->ui_in, s->c->uio_in, s->c->uo_out, s->c->uio_out, s->c->uio_oe);
  s->used |= s->c->uio_oe | (uint32_t)(0xF0 & ~s->c->uo_out) << 8;
  if (s->first || w != s->last) { s->log.push_back(s->t << 16 | w); s->last = w; s->first = false; }
  s->c->clk = 1; s->c->eval(); s->t++; return w;
}
extern "C" {
void *chip_new(const char *dump) { Sim *s = new Sim; s->c = new Vchip(&s->ctx); if (dump) s->dump = fopen(dump, "w");
  s->c->ena = 1; s->c->rst_n = 0; for (int i = 0; i < 10; i++) tick(s); s->c->rst_n = 1; for (int i = 0; i < 5; i++) tick(s); return s; }
void chip_free(void *p) { Sim *s = (Sim *)p; if (s->dump) fclose(s->dump); delete s->c; delete s; }
uint64_t chip_time(void *p) { return ((Sim *)p)->t; }
uint32_t chip_used(void *p) { return ((Sim *)p)->used; }   // wires the chip has driven so far (uo_out: pulled low)
uint64_t chip_clash(void *p) { return ((Sim *)p)->clash; }
void chip_event(void *p, uint64_t t, int drv, int val) { ((Sim *)p)->q.push_back({t, (uint16_t)drv, (uint16_t)val}); }  // times must not go back
uint64_t chip_run(void *p, uint64_t n, int stop_on_change) { Sim *s = (Sim *)p; uint16_t w0 = s->last;   // returns clocks run
  uint64_t i = 0; for (; i < n; i++) { uint16_t w = tick(s); if (stop_on_change && w != w0) { i++; break; } } return i; }
void chip_xfer(void *p, const uint8_t *in, uint8_t *out, int n) { Sim *s = (Sim *)p; int H = s->half;
  auto w = [&](int k) { for (int i = 0; i < k; i++) tick(s); };
  s->host = 0; w(H);
  for (int b = 0; b < n; b++) { uint8_t r = 0;
    for (int i = 7; i >= 0; i--) { s->host = (in[b] >> i & 1) << 2; w(H); s->host |= 1; r = r << 1 | (s->c->uo_out & 1); w(H); s->host &= ~1; }
    out[b] = r; }
  w(H); s->host = 2; w(H); }
uint64_t chip_log(void *p, uint64_t *out, uint64_t max) { Sim *s = (Sim *)p; uint64_t n = s->log.size(); if (out) for (uint64_t i = 0; i < n && i < max; i++) out[i] = s->log[i]; return n; }
}
