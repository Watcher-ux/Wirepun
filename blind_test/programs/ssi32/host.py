"""Talking: CTRL LUN SIZE CRC and the data to engine 1, the ACK byte to engine 0; the program makes the fill zeros and both frames' lengths.
Listening: spi_slow.pasm; the answer is loaded beforehand (68 bytes, the host tops up the FIFO)."""
def pack(m): return {1: m["send"][0][:4 + m["send"][0][2]], 0: m["send"][1][:1]}
def listen_pack(m): return {1: m["back"][0] + m["back"][1]}
def unpack(rx): return rx[0]
