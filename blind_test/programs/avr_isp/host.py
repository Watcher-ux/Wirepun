"""The instructions' bytes, both ways. RESET, the waits, the clock, the echo and which instruction gets an answer are the program's work. Listening,
the host loads what the reads will find (signature, fuses, memory), known before the start. Talking, engine 2 holds what came back on miso."""
def pack(m): return {0: [b for x in m["send"] for b in x]}
def listen_pack(m): return {3: list(m["back"])} if m["back"] else {}
def unpack(rx): return rx[0]
