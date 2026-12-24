"""Talking: what the master sends (ROM part to engine 0, the rest to engine 1) and FF for every byte to be read, as any 1-Wire master does; what came
back is in engine 2's FIFO. Listening: the memory's or scratchpad's content (with its CRC) loaded before the start; the CRC-16 after a Write
Scratchpad the chip works out itself."""
def pack(m): return {0: [0x55] + list(m["rom"]) if m["rom"] else [0xCC], 1: list(m["send"]) + [0xFF] * len(m["back"])}
def listen_pack(m): return {} if m["send"][0] == 0x0F else {0: list(m["back"])}
def unpack(rx): return rx[0]
