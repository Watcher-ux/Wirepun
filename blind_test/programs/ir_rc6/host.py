"""Three bytes each way. Talking: the toggle bit is the first bit of its byte (only that bit is sent). Listening: it is the last bit of the first byte."""
def pack(m): return {0: [m["toggle"] << 7, m["address"], m["command"]]}
def unpack(rx):
    r = rx[0]; return [x & 1 if i % 3 == 0 else x for i, x in enumerate(r)]
