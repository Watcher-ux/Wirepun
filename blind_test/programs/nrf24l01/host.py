"""spi.pasm (the general SPI program of adf435x, one row added). Talking: the mosi bytes, the FFs of a read included; engine 2 holds what came back on
miso. Listening: the radio's STATUS and register or FIFO content, loaded before the start; it is sent from the first bit of the frame on."""
def pack(m): return {0: list(m["send"])}
def listen_pack(m): return {1: list(m["back"])}
def unpack(rx): return rx[0]
