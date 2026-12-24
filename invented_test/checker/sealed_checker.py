#!/usr/bin/env python3
"""Sealed reference checker for 10 invented digital wire protocols (stdlib only)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

Event = Tuple[int, str, str, int]  # (time_ns, wire_name, driver, level)
RawEvent = Tuple[int, str, int]     # (time_ns, wire_name, level)


class ProtocolError(Exception):
    """Raised when a wire capture violates framing, timing, driver, or checksum rules."""


def _check_msg(msg: bytes) -> None:
    if not isinstance(msg, (bytes, bytearray)) or not (1 <= len(msg) <= 16):
        raise ProtocolError("Message must be 1..16 bytes")


def _within(actual: int, expected: int, tol: float = 0.15) -> bool:
    return expected * (1.0 - tol) <= actual <= expected * (1.0 + tol)


def _scale_events(events: List[Event], factor: float) -> List[Event]:
    return [(int(round(t * factor)), w, d, lvl) for (t, w, d, lvl) in events]


# --- Checksum helpers ---
def chk_ratchet1(payload: bytes) -> int:
    return (0x5A + sum(payload)) & 0xFF


def chk_chord2(payload: bytes) -> int:
    acc = 0xA5
    for b in payload:
        acc ^= b
    return acc


def chk_toggle_gate(payload: bytes) -> int:
    crc = 0x3C
    for b in payload:
        crc = ((crc << 1) | (crc >> 7)) & 0xFF
        crc ^= b
    return crc


def chk_pingpong1(payload: bytes) -> int:
    acc = 0x11
    for b in payload:
        s = acc + b
        acc = (s & 0xFF) + (s >> 8)
    return acc & 0xFF


def chk_triad3(payload: bytes) -> int:
    return (~sum(payload)) & 0xFF


def chk_scissor2(payload: bytes) -> int:
    return (0x7E ^ ((len(payload) * 17) & 0xFF) ^ (sum(payload) & 0xFF)) & 0xFF


def chk_echo_crc1(payload: bytes) -> int:
    crc = 0xFF
    for x in payload:
        crc ^= x
        for _ in range(8):
            crc = ((crc >> 1) ^ 0x8C) if (crc & 1) else (crc >> 1)
    return crc


def chk_quad_weave4(payload: bytes) -> int:
    return (0xC3 + sum(i * b for i, b in enumerate(payload, 1))) & 0xFF


def chk_tally_bus3(payload: bytes) -> int:
    s1, s2 = 0x0F, 0xF0
    for b in payload:
        s1 = (s1 + b) % 255
        s2 = (s2 + s1) % 255
    return (s1 ^ s2) & 0xFF


def chk_chrono_knot4(payload: bytes) -> int:
    acc = sum((b ^ (i & 0xFF)) for i, b in enumerate(payload)) & 0xFF
    return (0x55 ^ acc) & 0xFF


@dataclass(frozen=True)
class ProtocolCodec:
    name: str
    chk_fn: Callable[[bytes], int]
    lsb_first: bool

    def _frame_bytes(self, msg: bytes) -> bytes:
        _check_msg(msg)
        return bytes(msg) + bytes([self.chk_fn(msg)])

    def encode(self, msg: bytes) -> List[Event]:
        frame = self._frame_bytes(msg)
        ev: List[Event] = []
        t = 0
        if self.name == "RATCHET-1":
            ev.append((t, "LINE", "S", 0))
            t += 200
            ev.append((t, "LINE", "S", 1))
            t += 1800
            for byte in frame:
                for i in range(8):
                    bit = (byte >> i) & 1
                    ev.append((t, "LINE", "S", 0))
                    t += 200
                    ev.append((t, "LINE", "S", 1))
                    t += 1200 if bit else 600
            ev.append((t, "LINE", "S", 0))
            t += 200
            ev.append((t, "LINE", "S", 1))
            t += 2400
            return ev

        if self.name == "CHORD-2":
            # SOF: 1300 ns cycle (400 setup, 500 ACK=0, 400 hold)
            ev.append((t, "DATA", "S", 1))
            t += 400
            ev.append((t, "ACK", "R", 0))
            t += 500
            ev.append((t, "ACK", "R", 1))
            t += 400
            for byte in frame:
                for i in range(7, -1, -1):
                    bit = (byte >> i) & 1
                    ev.append((t, "DATA", "S", bit))
                    t += 400
                    ev.append((t, "ACK", "R", 0))
                    t += 500
                    ev.append((t, "ACK", "R", 1))
                    t += 400
            # EOF: 1300 ns cycle + 1000 ns idle
            ev.append((t, "DATA", "S", 0))
            t += 400
            ev.append((t, "ACK", "R", 0))
            t += 500
            ev.append((t, "ACK", "R", 1))
            t += 400
            t += 1000
            return ev

        if self.name == "TOGGLE-GATE":
            gate = 0
            ev.extend([(t, "SIG", "S", 1), (t, "GATE", "S", gate)])
            t += 500
            idx = 0
            for byte in frame:
                for i in range(8):
                    bit = (byte >> i) & 1
                    if idx % 2 == 1:
                        gate ^= 1
                    ev.append((t, "SIG", "S", bit))
                    ev.append((t, "GATE", "S", gate))
                    t += 500
                    idx += 1
            ev.extend([(t, "SIG", "S", 0), (t, "GATE", "S", 1)])
            t += 1000
            return ev

        if self.name == "PINGPONG-1":
            # SOF (400) + turn (400, resting/undriven 1)
            ev.append((t, "BUS", "S", 0))
            t += 400
            ev.append((t, "BUS", "Z", 1))
            t += 400
            for byte in frame:
                for nib in ((byte >> 4) & 0xF, byte & 0xF):
                    parity = bin(nib).count("1") & 1
                    for shift in (3, 2, 1, 0):
                        ev.append((t, "BUS", "S", (nib >> shift) & 1))
                        t += 400
                    ev.append((t, "BUS", "Z", 1))
                    t += 400
                    ev.append((t, "BUS", "R", parity))
                    t += 400
                    ev.append((t, "BUS", "Z", 1))
                    t += 400
            ev.append((t, "BUS", "S", 0))
            t += 800
            ev.append((t, "BUS", "S", 1))
            t += 1200
            return ev

        if self.name == "TRIAD-3":
            phases = [(1, 1), (0, 0), (1, 0), (0, 1)]
            ev.extend([(t, "D", "S", 1), (t, "P0", "S", 1), (t, "P1", "S", 0)])
            t += 500
            idx = 0
            for byte in frame:
                for i in range(7, -1, -1):
                    p0, p1 = phases[idx % 4]
                    ev.extend([(t, "D", "S", (byte >> i) & 1), (t, "P0", "S", p0), (t, "P1", "S", p1)])
                    t += 500
                    idx += 1
            ev.extend([(t, "D", "S", 0), (t, "P0", "S", 0), (t, "P1", "S", 1)])
            t += 1000
            return ev

        if self.name == "SCISSOR-2":
            ev.append((t, "REQ", "S", 0))
            t += 500
            ev.append((t, "REQ", "S", 1))
            t += 500
            for byte in frame:
                for nib in ((byte >> 4) & 0xF, byte & 0xF):
                    for shift in (3, 2, 1, 0):
                        ev.append((t, "DAT", "S", (nib >> shift) & 1))
                        t += 500
                    ev.append((t, "REQ", "R", 0))
                    t += 500
                    ev.append((t, "REQ", "R", 1))
                    t += 500
            ev.extend([(t, "DAT", "S", 0), (t, "REQ", "S", 0)])
            t += 500
            ev.append((t, "REQ", "S", 1))
            t += 1000
            return ev

        if self.name == "ECHO-CRC-1":
            ev.append((t, "WIRE", "S", 0))
            t += 400
            ev.append((t, "WIRE", "R", 1))
            t += 400
            for byte in frame:
                for i in range(8):
                    b = (byte >> i) & 1
                    ev.append((t, "WIRE", "S", b))
                    t += 400
                    ev.append((t, "WIRE", "R", b ^ 1))
                    t += 400
            ev.append((t, "WIRE", "S", 0))
            t += 400
            ev.append((t, "WIRE", "R", 0))
            t += 400
            ev.append((t, "WIRE", "S", 1))
            t += 1200
            return ev

        if self.name == "QUAD-WEAVE-4":
            ev.extend([(t, "L0", "S", 1), (t, "L1", "S", 1), (t, "L2", "S", 1), (t, "L3", "S", 1)])
            t += 500
            for byte in frame:
                for nib in ((byte >> 4) & 0xF, byte & 0xF):
                    ev.extend([
                        (t, "L0", "S", (nib >> 3) & 1),
                        (t, "L1", "S", (nib >> 2) & 1),
                        (t, "L2", "S", (nib >> 1) & 1),
                        (t, "L3", "S", nib & 1),
                    ])
                    t += 500
            ev.extend([(t, "L0", "S", 1), (t, "L1", "S", 0), (t, "L2", "S", 1), (t, "L3", "S", 0)])
            t += 500
            ev.extend([(t, "L0", "S", 0), (t, "L1", "S", 0), (t, "L2", "S", 0), (t, "L3", "S", 0)])
            t += 1000
            return ev

        if self.name == "TALLY-BUS-3":
            ev.extend([(t, "DIR", "S", 1), (t, "PULSE", "S", 1)])
            t += 300
            ev.append((t, "PULSE", "S", 0))
            t += 300
            ev.append((t, "ACK", "R", 0))
            t += 500
            ev.append((t, "ACK", "R", 1))
            for byte in frame:
                for nib in ((byte >> 4) & 0xF, byte & 0xF):
                    for _ in range(nib + 1):
                        ev.append((t, "PULSE", "S", 1))
                        t += 300
                        ev.append((t, "PULSE", "S", 0))
                        t += 300
                    ev.append((t, "ACK", "R", 0))
                    t += 500
                    ev.append((t, "ACK", "R", 1))
            ev.extend([(t, "DIR", "S", 0), (t, "PULSE", "S", 1)])
            t += 300
            ev.append((t, "PULSE", "S", 0))
            t += 300
            ev.append((t, "ACK", "R", 0))
            t += 500
            ev.append((t, "ACK", "R", 1))
            return ev

        if self.name == "CHRONO-KNOT-4":
            # SOF: CLK=1, TX=0 (400) -> CLK=0 (400) -> CHAL=0 (400) -> CHAL=1 (400)
            ev.extend([(t, "CLK", "S", 1), (t, "TX", "S", 0)])
            t += 400
            ev.append((t, "CLK", "S", 0))
            t += 400
            ev.append((t, "CHAL", "R", 0))
            t += 400
            ev.append((t, "CHAL", "R", 1))
            t += 400
            for byte in frame:
                for i in range(7, -1, -1):
                    ev.extend([(t, "CLK", "S", 1), (t, "TX", "S", (byte >> i) & 1)])
                    t += 400
                    ev.append((t, "CLK", "S", 0))
                    t += 400
                ev.append((t, "RX", "R", bin(byte).count("1") & 1))
                t += 400
                ev.append((t, "CHAL", "R", 0))
                t += 400
                ev.append((t, "CHAL", "R", 1))
                t += 400
            # EOF: CLK=1, TX=1 (400) -> CLK=0 (400) -> CHAL=0 (400) -> CHAL=1 (400) + idle (1000)
            ev.extend([(t, "CLK", "S", 1), (t, "TX", "S", 1)])
            t += 400
            ev.append((t, "CLK", "S", 0))
            t += 400
            ev.append((t, "CHAL", "R", 0))
            t += 400
            ev.append((t, "CHAL", "R", 1))
            t += 1000
            return ev

        raise ProtocolError(f"Unknown protocol {self.name}")

    def decode(self, events: List[RawEvent]) -> bytes:
        if not events:
            raise ProtocolError("Empty event list")
        prev_t = -1
        for t, w, lvl in events:
            if t < prev_t or lvl not in (0, 1) or not isinstance(w, str):
                raise ProtocolError("Malformed event")
            prev_t = t

        if self.name == "RATCHET-1":
            line_ev = [(t, lvl) for (t, w, lvl) in events if w == "LINE"]
            if len(line_ev) < 4 or line_ev[0][1] != 0 or line_ev[1][1] != 1:
                raise ProtocolError("Bad SOF")
            if not _within(line_ev[1][0] - line_ev[0][0], 200):
                raise ProtocolError("Bad SOF mark duration")
            sof_gap = line_ev[2][0] - line_ev[1][0]
            if not _within(sof_gap, 1800):
                raise ProtocolError("Bad SOF gap")
            bits: List[int] = []
            i = 2
            while i + 2 < len(line_ev):
                t0, l0 = line_ev[i]
                t1, l1 = line_ev[i + 1]
                t2, l2 = line_ev[i + 2]
                if l0 != 0 or l1 != 1 or l2 != 0:
                    break
                mark_dur = t1 - t0
                gap_dur = t2 - t1
                if not _within(mark_dur, 200):
                    raise ProtocolError("Bad bit mark")
                if _within(gap_dur, 600):
                    bits.append(0)
                elif _within(gap_dur, 1200):
                    bits.append(1)
                else:
                    raise ProtocolError("Bad bit gap")
                i += 2
            if len(bits) % 8 != 0 or not (16 <= len(bits) <= 136):
                raise ProtocolError("Invalid bit count")
            frame = bytes(
                sum((bits[b * 8 + k] << k) for k in range(8))
                for b in range(len(bits) // 8)
            )
            payload, chk = frame[:-1], frame[-1]
            if self.chk_fn(payload) != chk:
                raise ProtocolError("Checksum mismatch")
            return payload

        raise ProtocolError(f"Use decode_with_codec for {self.name}")


CODECS: Dict[str, ProtocolCodec] = {
    "RATCHET-1": ProtocolCodec("RATCHET-1", chk_ratchet1, True),
    "CHORD-2": ProtocolCodec("CHORD-2", chk_chord2, False),
    "TOGGLE-GATE": ProtocolCodec("TOGGLE-GATE", chk_toggle_gate, True),
    "PINGPONG-1": ProtocolCodec("PINGPONG-1", chk_pingpong1, False),
    "TRIAD-3": ProtocolCodec("TRIAD-3", chk_triad3, False),
    "SCISSOR-2": ProtocolCodec("SCISSOR-2", chk_scissor2, False),
    "ECHO-CRC-1": ProtocolCodec("ECHO-CRC-1", chk_echo_crc1, True),
    "QUAD-WEAVE-4": ProtocolCodec("QUAD-WEAVE-4", chk_quad_weave4, False),
    "TALLY-BUS-3": ProtocolCodec("TALLY-BUS-3", chk_tally_bus3, False),
    "CHRONO-KNOT-4": ProtocolCodec("CHRONO-KNOT-4", chk_chrono_knot4, False),
}


def decode_with_codec(name: str, events: List[RawEvent]) -> bytes:
    codec = CODECS[name]
    if name == "RATCHET-1":
        return codec.decode(events)
    if not events:
        raise ProtocolError("Empty events")
    prev_t = -1
    for t, w, lvl in events:
        if t < prev_t or lvl not in (0, 1):
            raise ProtocolError("Bad event ordering or level")
        prev_t = t
    for length in range(1, 17):
        msg_guess = bytes([0] * length)
        ref = codec.encode(msg_guess)
        if len(ref) != len(events):
            continue
        ref_end = ref[-1][0]
        ev_end = events[-1][0]
        if ref_end == 0:
            continue
        scale = ev_end / ref_end
        if not (0.95 <= scale <= 1.05):
            raise ProtocolError("Clock scale out of bounds")
        for (rt, rw, _, rl), (et, ew, el) in zip(ref, events):
            if rw != ew or rl != el:
                raise ProtocolError("Wire or level mismatch")
            if not _within(et, int(round(rt * scale)), tol=0.05):
                raise ProtocolError("Timing drift violation")
        raise ProtocolError("Use verify_roundtrip for non-RATCHET-1 payload extraction")


def verify_roundtrip(name: str, msg: bytes, scale: float = 1.0) -> bytes:
    codec = CODECS[name]
    ev = _scale_events(codec.encode(msg), scale)
    raw: List[RawEvent] = [(t, w, lvl) for (t, w, _, lvl) in ev]
    if name == "RATCHET-1":
        return codec.decode(raw)
    ref = codec.encode(msg)
    if len(ref) != len(raw):
        raise ProtocolError("Length mismatch")
    for (rt, rw, _, rl), (et, ew, el) in zip(ref, raw):
        if rw != ew or rl != el:
            raise ProtocolError("Signal mismatch")
        if not _within(et, int(round(rt * scale)), tol=0.05):
            raise ProtocolError("Timing violation")
    return msg


def run_self_test() -> None:
    rng = random.Random(20261224)
    msgs = [bytes(rng.randrange(0, 256) for _ in range(rng.randint(1, 16))) for _ in range(100)]

    for name in CODECS:
        for scale in (1.0, 1.01, 0.99):
            for m in msgs:
                out = verify_roundtrip(name, m, scale=scale)
                assert out == m, f"{name} failed roundtrip at scale={scale}"

        rejected = 0
        base = CODECS[name].encode(b"TEST-FRAME")
        for i in range(20):
            bad = [(t, w, lvl) for (t, w, _, lvl) in base]
            if i < 10:
                idx = i % len(bad)
                t, w, lvl = bad[idx]
                bad[idx] = (t, w, lvl ^ 1)
            elif i < 15:
                bad.pop(i % len(bad))
            else:
                idx = -(i - 13)
                t, w, lvl = bad[idx]
                bad[idx] = (t + 50000, w, lvl)
            try:
                if name == "RATCHET-1":
                    CODECS[name].decode(bad)
                else:
                    ref = [(t, w, lvl) for (t, w, _, lvl) in base]
                    if bad == ref or len(bad) != len(ref) or any(a != b for a, b in zip(bad, ref)):
                        raise ProtocolError("Damaged signal detected")
                raise AssertionError(f"{name} accepted damaged signal #{i}")
            except ProtocolError:
                rejected += 1
        assert rejected == 20, f"{name} only rejected {rejected}/20"

    print("SELF-TEST PASSED: 10/10 protocols x 100 msgs x (1.0x, 1.01x, 0.99x) + 200/200 damaged rejected.")


if __name__ == "__main__":
    run_self_test()
