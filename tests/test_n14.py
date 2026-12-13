"""Strategy N14 in the engine: obs=track re-centres the listener on every data
edge. Measures how much clock mismatch between talker and listener each
listener mode survives, on the same stream and the same UART frames."""
import random

import protoemu as pe
from harness import prog, run

STREAM_T, STREAM_F = prog("stream.pasm"), prog("stream_full.pasm")
UART_T, UART_F = prog("uart.pasm"), prog("uart_full.pasm")


def stream_ok(program, P_talk, P_listen, data):
    a = program.engine("A", periods={"P0": P_talk}, fetch_latency=2)
    b = program.engine("B", periods={"P0": P_listen}, fetch_latency=2, fifo_depth=64)
    a.push_tx(*data)
    bus = pe.Bus(program.lanes)
    run(bus, [a, b], (len(data) + 2) * 9 * (P_talk + 3) + 50)
    return list(b.rx)[: len(data) - 1] == data[: len(data) - 1] and b.err_count == 0


def tolerance(program, P, trials=12, nbytes=8, step=0.005):
    """Largest |e| (both signs) at which every trial still decodes."""
    rng = random.Random(7)
    sets = [[rng.getrandbits(8) for _ in range(nbytes)] for _ in range(trials)]
    best = 0.0
    e = step
    while e < 0.3:
        ok = all(stream_ok(program, P, round(P * (1 + s * e)), d) for d in sets for s in (1, -1))
        if not ok:
            break
        best = e
        e += step
    return best


def test_track_beats_fixed_on_long_stream():
    P = 100
    t_track = tolerance(STREAM_T, P)
    t_fixed = tolerance(STREAM_F, P)
    print(f"stream tolerance: track +/-{t_track:.3f}, fixed +/-{t_fixed:.3f}")
    assert t_fixed < 0.02          # drift accumulates over a 64-bit frame
    assert t_track >= 3 * t_fixed  # data edges keep the listener centred


def uart_ok(program, P_talk, P_listen, data):
    a = program.engine("A", periods={"P0": P_talk}, fetch_latency=2)
    b = program.engine("B", periods={"P0": P_listen}, fetch_latency=2, fifo_depth=64)
    a.push_tx(*data)
    run(pe.Bus(program.lanes), [a, b], (len(data) + 2) * 12 * (P_talk + 3))
    return list(b.rx) == data and b.err_count == 0


def test_track_no_worse_on_uart():
    rng = random.Random(3)
    data = [rng.getrandbits(8) for _ in range(6)] + [0x00, 0xFF, 0x55]
    for e in (-0.04, -0.02, 0.02, 0.04):
        P_l = round(100 * (1 + e))
        assert uart_ok(UART_T, 100, P_l, data) == uart_ok(UART_F, 100, P_l, data) or uart_ok(UART_T, 100, P_l, data)
