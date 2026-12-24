"""The request's bytes as they are, both ways, CRC included (the message holds it). 17 bytes: the last one goes to engine 1, so that all are in before the
start. Listening: the server's answer is loaded beforehand, the program itself finds the end of the request. When talking, engine 2 takes in the answer."""
def pack(m):
    q = m["request"]; return {0: list(q[:16]), 1: list(q[16:])} if q[16:] else {0: list(q)}
def listen_pack(m): return {1: list(m["reply"])}
def unpack(rx): return rx[0]
