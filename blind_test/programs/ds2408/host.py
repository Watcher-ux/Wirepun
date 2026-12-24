"""Talking: the ROM part to engine 0, the function and FF for every byte to be read to engine 1; what came back is in engine 2's FIFO. Listening: what the device
holds (registers and their CRC-16, pin levels) is loaded before the start; the AA after 5A and the ones after C3 the chip makes itself."""
def pack(m): return {0: [m["cmd"]] + (list(m["rom"]) if m["cmd"] == 0x55 else []), 1: list(m["send"]) + [0xFF] * len(m["back"])}
def listen_pack(m): b = list(m["back"])[m["send"][0] == 0x5A:]; return {0: b} if b and m["send"][0] != 0xC3 else {}
def unpack(rx): return rx[0]
