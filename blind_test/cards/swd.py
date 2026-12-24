"""SWD, ARM's two-wire debug port: one complete transfer, a read or a write of a 32-bit register, acknowledged with OK, at 1 MHz.

Documents: ARM Debug Interface Architecture Specification ADIv5 (IHI 0031), chapter "The Serial Wire Debug Port"; its write sequence is repeated in the Cortex-M3
manual, page 274 (https://www.manualslib.com/manual/1299290/Arm-Cortex-M3.html?page=274). Clock limits from Microchip's SWD timing table
(https://onlinedocs.microchip.com/oxy/GUID-22527069-B4D6-49B9-BACC-3AF1C52EB48C-en-US-21/GUID-9D442109-7533-4393-8D83-F970512D9147.html).

Wires:
    swclk   clock, always driven by the host (the debugger), rests 0
    swdio   data, both ways, with a pull-up. The host drives it, except while the target answers; in each change of direction nobody does (reads 1).
            At rest, before and after a transfer, the host holds it at 0.
Everything goes least significant bit first.

Clock edges. The host changes swdio after a FALLING edge of swclk, and the target takes it at the RISING edge. The target changes swdio after a RISING edge
(here within 300 ns); the host takes it at the next rising edge or, just as well, at the falling edge between.

One transfer = 46 clocks. Numbered by their rising edges:
    clocks 1-8     the host's request: 1 (start), APnDP, RnW, A2, A3, parity, 0 (stop), 1 (park)
                   parity = APnDP xor RnW xor A2 xor A3
    then the host lets go, at the falling edge after rising edge 8
    clock 9        turnaround: at this rising edge the target takes over the wire and puts its first bit there
    clocks 10-12   the acknowledge as the host takes it at these rising edges: 1, 0, 0 = OK (the target puts them there after rising edges 9, 10, 11)
  a WRITE goes on:
    clock 13       turnaround: the target has let go after rising edge 12; the host takes over at the falling edge after rising edge 13
    clocks 14-45   the host's data, D0 ... D31
    clock 46       the host's parity bit = xor of the 32 data bits
  a READ goes on:
    clocks 13-44   the target's data, D0 ... D31 as the host takes it at these edges (put there after rising edges 12 to 43)
    clock 45       the target's parity bit = xor of the 32 data bits (put there after rising edge 44); the target lets go after rising edge 45
    clock 46       turnaround: the host takes over at the falling edge after rising edge 46
Then the host holds swdio at 0 and gives at least 8 more clocks, the idle cycles that let the target finish. After that swclk may stop at 0.

Timing: swclk 500 ns high, 500 ns low. Allowed when talking: at least 100 ns and at most 500 us each. swdio steady from 20 ns before to 20 ns after the
rising edge that takes it.

Message: m = {"ap": 0 or 1 (APnDP), "read": 0 or 1 (RnW), "addr": 0, 4, 8 or 12 (A2 is its bit 2, A3 its bit 3), "data": 32 bits}. In a read, data is what the target answers.
The connection is taken as set up before (line reset, the switch from JTAG, the first IDCODE read); these are messages of their own.
The target always answers OK. WAIT and FAULT, which end a transfer early, don't occur here.

Talk: the chip is the host; the card's partner is the target.
Listen: the chip is the target: it takes in the request, acknowledges any request with OK, takes in the data of a write, and answers a read with m["data"] and its parity.
Bytes (rx): the request as one byte, first bit = bit 0, start, parity, stop and park included; then, only for a write, the four data bytes, the lowest first.
The data's parity bit is not handed over; it is right in all messages.
Examples: write 0x50000000 to DP address 4 (CTRL/STAT) = A9 00 00 00 50, data parity 0. Read DP address 0 (IDCODE) = A5.

sigrok prints the request by its register name, OK, and the data; it prints the parity only when it is wrong. It takes the target's bits at falling edges."""
ID, WIRES, IDLE = "swd", ["swclk", "swdio"], {"swclk": 0, "swdio": 0}
STACK, SHOW = "swd:swclk={swclk}:swdio={swdio}", "swd=reset:enable:read:write:ack:data:parity"
LIMITS = [("swclk", None, 100, 500_000)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["swdio"]
def message(rng):
    ap, rd = rng.randrange(2), rng.randrange(2)
    addr = rng.choice([0, 4, 8] if not ap and not rd else [0, 4, 8, 12])                  # there is no plain write to DP address 12
    return dict(ap=ap, read=rd, addr=addr, data=rng.choice([rng.randrange(1 << 32)] * 3 + [rng.randrange(256)]))
def bits(m): return 56                                    # request 8, acknowledge 8, data 32, parity 8
def request(m):
    f = [m["ap"], m["read"], m["addr"] >> 2 & 1, m["addr"] >> 3 & 1]
    return [1] + f + [sum(f) & 1, 0, 1]
def data(m): d = [m["data"] >> i & 1 for i in range(32)]; return d + [sum(d) & 1]          # with the parity bit
def name(ap, rd, addr):
    if ap: return ("R" if rd else "W") + " AP%x" % addr
    return ({0: "IDCODE", 4: "R CTRL/STAT", 8: "RESEND", 12: "RDBUFF"} if rd else {0: "W ABORT", 4: "W CTRL/STAT", 8: "W SELECT", 12: "W RESERVED"})[addr]
def lines(m): return [name(m["ap"], m["read"], m["addr"]), "OK", "0x%08x" % m["data"]]
def rx(m): return [sum(b << i for i, b in enumerate(request(m)))] + ([] if m["read"] else list(m["data"].to_bytes(4, "little")))
def duration(m): return 10_000 + 54 * 1000 + 20_000
class Partner:
    """The target. It counts rising edges from the start bit on and puts its bits on swdio 40 ns after rising edges."""
    def __init__(s, m):
        s.clk, s.n = 0, 0; q = [1, 0, 0] + (data(m) if m["read"] else [])
        s.plan = {9 + i: b for i, b in enumerate(q)}; s.plan[9 + len(q)] = None
    def see(s, ns, w):
        act = []
        if w["swclk"] and not s.clk and (s.n or w["swdio"]):
            s.n += 1
            if s.n in s.plan: act = [(40, {"swdio": s.plan[s.n]})]
        s.clk = w["swclk"]
        return act
# ---- the reference signal: not shown to the program writer ----
def host(m):
    """What the host puts on swdio for each of the 54 clocks, None = let go."""
    return request(m) + [None] * 4 + ([None] * 34 if m["read"] else [None] + data(m)) + [0] * 8
def reference(m):
    t, out = 10_000, []
    for x in host(m): out += [(t - 460, {"swdio": x}), (t, {"swclk": 1}), (t + 500, {"swclk": 0})]; t += 1000
    return out
def lines_alone(m):
    """No target: sigrok reads 111 = NOREPLY and then looks for new requests, also inside the host's data. This follows it through those."""
    out, state, edge, skip, got = [], "req", 1, 0, ""
    for x in host(m):
        for e in (1, 0):
            if e != edge: continue
            if skip: skip -= 1; continue
            got += "0" if x == 0 else "1"
            if state == "req":
                r = got[-8:]
                if got.endswith("0111100111100111"): out.append("JTAG->SWD"); got = ""
                elif len(r) == 8 and r[0] == "1" and r[6:] == "01":
                    ap, rd, a2, a3 = map(int, r[1:5]); out.append(name(ap, rd, a2 * 4 + a3 * 8)); state, edge, skip, got = "ack", 0, 1, ""
            elif state == "ack" and len(got) == 3:
                a = {"100": "OK", "001": "FAULT", "010": "WAIT", "111": "NOREPLY"}.get(got, "ERROR"); out.append(a); got = ""
                if a == "OK": state, edge, skip = "data", 0 if rd else 1, 0 if rd else 2
                else: state, edge, skip = "req", 1, int(a in ("FAULT", "WAIT"))
            elif state == "data" and len(got) == 32: out.append("0x%08x" % int(got[::-1], 2)); state = "end"
    return out
