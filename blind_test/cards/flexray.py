"""FlexRay: one message is one frame of the static segment on one channel (A) at 10 Mbit/s, with 2 to 8 payload bytes.

Documents: FlexRay Protocol Specification 3.0.1 / 2.1A (frame coding in chapter 3, frame format in chapter 4), checked against: NXP AN12233 (https://www.nxp.com/docs/en/application-note/AN12233.pdf: header
fields, both CRCs, null frames, 10 Mbit/s), the paper https://www.scriptkiller.de/pub/flexray4linux/arndt09_flexray_comm_interface.pdf (order on the wire) and Wikipedia (clocks 0.15 % off at
most, so 0.3 % between two nodes). From general knowledge of the specification: the start sequence's 3 to 15 bits, the 11 idle bits.

WIRE  channel: the bus as logic, as between controller and bus driver: plain levels. Rest = 1. Nobody else drives while a node sends in its slot, and FlexRay has no acknowledge.
BIT   100 ns, plain levels (NRZ), most significant bit first in every field and byte. A receiver lines up again on the falling edge in every byte start sequence.

ON THE WIRE, in this order:
  TSS  transmission start sequence: 0 for 9 bits here (a network sets 3 to 15; a receiver must take any of these, as drivers shorten it)
  FSS  frame start sequence: one 1
  each byte of the frame (5 header bytes, payload, 3 CRC bytes): BSS, byte start sequence = 1 then 0, then the 8 bits of the byte
  FES  frame end sequence: 0 then 1
  after that the wire stays 1; after 11 bits of 1 the channel counts as idle.
HEADER, 40 bits:  reserved 0 | payload preamble indicator PPI | null frame indicator NFI | sync frame indicator | startup frame indicator | frame ID, 11 bits | payload length, 7 bits |
  header CRC, 11 bits | cycle count, 6 bits
  Payload length = number of payload bytes / 2, so 1 to 4 here. Frame ID 1 to 1023 (the static segment's range). Startup is 1 only if sync is 1.
  NFI is 0 for a null frame ("nothing new to say"; then PPI is 0 and all payload bytes are 00), 1 for a normal frame. PPI = 1 says that the payload begins with network management data.
HEADER CRC  over 20 bits: sync, startup, frame ID, payload length. Polynomial 0x385 (x^11+x^9+x^8+x^7+x^2+1), start value 0x01A:
  c = start; for each bit b: f = b ^ (c >> 10 & 1); c = c << 1 & 0x7FF; if f: c ^= 0x385.
FRAME CRC  over the 40 header bits and the payload, without TSS, FSS, BSS. 24 bits, polynomial 0x5D6DCB, start value 0xFEDCBA (channel A), same way of counting. Sent high byte first.
EXAMPLE  sync 1, startup 0, PPI 0, ID 5, cycle 3, payload 12 34: header 30 05 03 C3 03 (header CRC 70C), payload 12 34, frame CRC 6C F4 0D.

m = {"ppi", "nfi", "sync", "startup": 0 or 1, "id": number, "cycle": 0 to 63, "data": [2, 4, 6 or 8 bytes]}
TALK    the chip is the sending node. The frame begins within 30 us of the start.
LISTEN  the chip is a receiving node; it only listens. The sender's clock is off by up to 0.3 %. The bus is idle for 30 us before the frame and 15 us after it.
rx = the 5 header bytes as they are on the wire (header CRC included), then the payload bytes. The payload length says how many. The frame CRC is only a check; it is always right here.
  The example -> 30 05 03 C3 03 12 34.
Left out: frames of the dynamic segment (they have a trailing sequence after the FES), wake-up patterns, the slot timing of a whole cycle.
READER  sigrok's own, channel A, 10 Mbit/s. It prints every bit (BSS bits as a kind of their own, a bare "1" or "0" all the same), every field, and checks both CRCs."""
ID, WIRES, IDLE = "flexray", ["channel"], {"channel": 1}
STACK = "flexray:channel={channel}:channel_type=A:bitrate=10000000"
SHOW = "flexray=tss:fss:reserved-bit:ppi:null-frame:sync-frame:startup-frame:id:length:header-crc:cycle:data-byte:frame-crc:cid-delimiter:bss:warnings:bit:cid:dts:cas"
LIMITS = [("channel", 0, 85, 1530), ("channel", 1, 85, 930)]                # one bit at least; 15 bits of TSS, or 8 one bits and a BSS bit, at most
CLOCK_ERROR = 0.003
WAYS = ("talk", "listen")
CAP = ""
BIT, TSS = 100, 9
def message(rng):
    nfi = int(rng.random() > .125); sync = rng.randrange(2); n = 2 * rng.randint(1, 4)
    return dict(ppi=rng.randrange(2) & nfi, nfi=nfi, sync=sync, startup=rng.randrange(2) & sync, id=rng.randint(1, 1023), cycle=rng.randrange(64), data=[rng.randrange(256) * nfi for _ in range(n)])
def num(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
def crc(b, n, poly, c):
    for x in b: f = x ^ c >> n - 1 & 1; c = c << 1 & (1 << n) - 1 ^ (poly if f else 0)
    return c
def hcrc(m): return crc([m["sync"], m["startup"]] + num(m["id"], 11) + num(len(m["data"]) // 2, 7), 11, 0x385, 0x01A)
def head(m):
    b = [0, m["ppi"], m["nfi"], m["sync"], m["startup"]] + num(m["id"], 11) + num(len(m["data"]) // 2, 7) + num(hcrc(m), 11) + num(m["cycle"], 6)
    return [int("".join(map(str, b[i:i + 8])), 2) for i in range(0, 40, 8)]
def fcrc(m): return crc([x for d in head(m) + m["data"] for x in num(d, 8)], 24, 0x5D6DCB, 0xFEDCBA)
def bits(m): return 8 * (5 + len(m["data"]) + 3)
def lines(m):
    b = [x for d in head(m) + m["data"] + list(fcrc(m).to_bytes(3, "big")) for x in num(d, 8)]; n = 40 + 8 * len(m["data"])
    at = {0: ["Reserved bit: 0"], 1: ["Payload preamble indicator: %d" % m["ppi"]], 2: ["Null frame indicator: %s frame" % ("data" if m["nfi"] else "null")], 3: ["Sync frame indicator: %d" % m["sync"]],
          4: ["Startup frame indicator: %d" % m["startup"]], 15: ["Frame ID: %d" % m["id"]], 22: ["Payload length: %d" % (len(m["data"]) // 2)], 33: ["Header CRC: 0x%X (OK)" % hcrc(m)], 39: ["Cycle: %d" % m["cycle"]],
          n: ["Data byte %d: 0x%02x" % x for x in enumerate(m["data"])], n + 23: ["Frame CRC: 0x%X (OK)" % fcrc(m)]}
    out = ["Transmission start sequence", "1", "FSS", "1", "0"]
    for i, x in enumerate(b):
        if i and i % 8 == 0: out += ["1", "0"]
        out += [str(x)] + at.get(i, [])
    return out + ["0", "1", "Frame end sequence"] + ["1"] * 11 + ["Channel idle delimiter"]
def rx(m): return head(m) + m["data"]
def duration(m): return 30_000 + (TSS + 1 + 10 * (8 + len(m["data"])) + 2) * BIT + 15_000
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    w = [0] * TSS + [1]
    for d in head(m) + m["data"] + list(fcrc(m).to_bytes(3, "big")): w += [1, 0] + num(d, 8)
    out, last = [], 1
    for i, x in enumerate(w + [0, 1]):
        if x != last: out.append((30_000 + i * BIT, {"channel": x})); last = x
    return out
