"""The bytes as they are, both ways. A command can have 24 bytes: the first 16 go to engine 0, the rest to engine 1, so that all are in before the start.
The module's answer (OK or ROK) is loaded beforehand; the program itself finds the end of the command. When talking, engine 2 takes in the answer."""
def pack(m): return {0: list(m["cmd"][:16]), 1: list(m["cmd"][16:])}
def listen_pack(m): return {1: list(m["reply"])}
def unpack(rx): return rx[0]
