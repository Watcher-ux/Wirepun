"""Talking: the ROM part to engine 0, the function and FF for every byte to be read to engine 1; what came back is in engine 2's FIFO. Listening: the bytes that
the device holds (scratchpad, power mode, pin state) are loaded before the start; the AA after A5 and 99 the chip makes itself."""
def pack(m): return {0: [m["cmd"]] + (list(m["rom"]) if m["cmd"] == 0x55 else []), 1: list(m["send"]) + [0xFF] * len(m["back"])}
def listen_pack(m): return {0: list(m["back"])} if m["back"] and m["send"][0] in (0xBE, 0xB4, 0xF5) else {}
def unpack(rx): return rx[0]
