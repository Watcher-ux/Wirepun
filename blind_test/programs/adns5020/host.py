"""The bytes the controller sends, both ways: for a write both, for a read the address alone (the program makes the read's clocks itself and hands over
what comes back). Listening, the registers' content is loaded before the start."""
def pack(m): return {0: [b for x in m for b in ([0x80 | x["reg"], x["data"]] if x["write"] else [x["reg"]])]}
def listen_pack(m): return {0: [x["data"] for x in m if not x["write"]]}
def unpack(rx): return rx[0]
