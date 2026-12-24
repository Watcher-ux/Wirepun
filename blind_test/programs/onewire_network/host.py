"""Talking: the ROM part to engine 0, the function and FF for every byte to be read to engine 1; for Search ROM only F0, to engine 2: the chip finds
the ROM code itself. What came back is in engine 3's FIFO (sn: every slot). Listening: the device's ROM code and its scratchpad, loaded before the start,
for two engines; which one is asked for the program sees on the wire. Engine 0 hands over the ROM part, engine 1 the function."""
def pack(m):
    if m["cmd"] == 0xF0: return {2: [0xF0]}
    if m["cmd"] == 0x33: return {0: [0x33] + [0xFF] * 8}
    return {0: [m["cmd"]] + (list(m["rom"]) if m["cmd"] == 0x55 else []), 1: list(m["send"]) + [0xFF] * len(m["back"])}
def listen_pack(m): return {0: list(m["rom"]), 1: list(m["back"])} if m["back"] else {0: list(m["rom"])}
def unpack(rx): return rx[0] + rx[1]
