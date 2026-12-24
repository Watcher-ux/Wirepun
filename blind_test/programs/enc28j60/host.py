"""The transactions' mosi bytes one after the other, both ways; where a transaction ends is the program's work. Listening, the host loads the
register's or memory's content beforehand (known before the message). Talking, engine 2 holds what came back on miso, byte for byte."""
def pack(m): return {0: [b for t in m["send"] for b in t]}
def listen_pack(m): return {1: list(m["back"])}
def unpack(rx): return rx[0]
