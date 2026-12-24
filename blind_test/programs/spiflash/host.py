"""The transactions' mosi bytes one after the other, both ways (the 00s of a read included); where a transaction ends and when the answer starts is
the program's work. Listening, the host loads the memory's or register's content before the start. Talking, engine 2 holds what came back on miso."""
def pack(m): return {0: [b for t in m["send"] for b in t]}
def listen_pack(m): return {1: list(m["back"])} if m["back"] else {}
def unpack(rx): return rx[0]
