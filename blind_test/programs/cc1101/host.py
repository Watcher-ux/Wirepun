"""spi.pasm is the general SPI program from adf435x. The bytes as they are, both ways; the CC1101's answer is known before the message."""
def pack(m): return {0: list(m["send"])}
def listen_pack(m): return {1: list(m["back"])}
def unpack(rx): return rx[0]
