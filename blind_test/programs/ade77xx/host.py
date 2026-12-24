"""spi.pasm (general SPI program of adf435x, mode 1). Talking: the din bytes, the 00s of a read included; every byte is followed by the pause of 1.5 us
that the first one needs. Engine 2 holds what came back on dout. Listening: in a read the register's content after one fill byte (FF, sent while the
command comes in, when the level doesn't matter), loaded before the start; in a write nothing, so dout is never driven."""
def pack(m): return {0: [m["write"] << 7 | m["reg"]] + (list(m["data"]) if m["write"] else [0] * len(m["data"]))}
def listen_pack(m): return {} if m["write"] else {1: [0xFF] + list(m["data"])}
def unpack(rx): return rx[0]
