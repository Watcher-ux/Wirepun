"""spi.pasm (the general SPI program of adf435x, unchanged). There is no chip select here: talking, its pad 0 is a spare wire; listening,
that pad floats at 1 and the lane is inverted, so it always counts as selected. The colours as bytes, both ways."""
def pack(m): return {0: [b for x in m for b in x]}
def unpack(rx): return rx[0]
