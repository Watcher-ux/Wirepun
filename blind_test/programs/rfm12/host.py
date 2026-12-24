"""spi.pasm, copied unchanged from nrf24l01. Talking: the command's two bytes; engine 2 holds what came back on miso.
Listening: the module's answer, loaded before the start; it is sent from cs's fall on."""
def pack(m): return {0: list(m["send"])}
def listen_pack(m): return {1: list(m["back"])}
def unpack(rx): return rx[0]
