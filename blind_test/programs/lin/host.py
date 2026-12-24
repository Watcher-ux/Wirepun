"""PID, data and checksum as they are; break and sync byte are the program's, in both directions. A slave's frame: the master hands over the PID only (engine 1
keeps the whole frame), the slave's data and checksum are loaded before the start."""
def pack(m): return {0: [m["pid"]] + (list(m["data"]) + [m["sum"]] if m["by"] == "master" else [])}
def listen_pack(m): return {1: list(m["data"]) + [m["sum"]]} if m["by"] == "slave" else {}
def unpack(rx): return rx[0]
