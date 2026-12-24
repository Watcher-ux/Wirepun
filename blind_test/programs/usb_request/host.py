"""Talking: the tokens' bytes (their CRC5 made here) for engine 0; the setup bytes, then the data to write, for engine 1. No PIDs of DATA or ACK, no lengths, no
CRC16: these are the program's. Listening: the device's own DATA packet (PID, data, CRC16 made here) is loaded beforehand; what the host sent comes back
packet after packet with the CRC16s, which are checked and taken off here (a token has 3 bytes, the lengths of DATA are in the request)."""
OUT, IN, SETUP, DATA0, DATA1, ACK = 0xE1, 0x69, 0x2D, 0xC3, 0x4B, 0xD2
def crc5(v):
    c = 31
    for i in range(11): c = c >> 1 ^ (0x14 if (c ^ v >> i) & 1 else 0)
    return c ^ 31
def crc16(data):
    c = 0xFFFF
    for b in data:
        for i in range(8): c = c >> 1 ^ (0xA001 if (c ^ b >> i) & 1 else 0)
    c ^= 0xFFFF; return [c & 255, c >> 8]
def pack(m):
    v = m["addr"] | m["ep"] << 7; v |= crc5(v) << 11; token = lambda pid: [pid, v & 255, v >> 8]
    out = {0: sum(map(token, {"interrupt": [IN], "read": [SETUP, IN, OUT], "write": [SETUP, OUT, IN], "none": [SETUP, IN]}[m["kind"]]), [])}
    if m["setup"]: out[1] = m["setup"] + (m["data"] if m["kind"] == "write" else [])
    return out
def listen_pack(m):
    d = [] if m["kind"] in ("write", "none") else list(m["data"]); return {2: [DATA1 if m["toggle"] else DATA0] + d + crc16(d)}
def unpack(rx):
    b, out, setup = list(rx[0]), [], None
    while b:
        n = 3 if b[0] & 3 == 1 else 1
        if b[0] & 3 == 3:                                        # DATA: 8 bytes after SETUP; after OUT what the request said
            n = 1 + (8 if setup is None else 0 if setup[0] & 128 else setup[6]); d = b[1:n]
            if setup is None: setup = d
            if b[n:n + 2] != crc16(d): return out                # damaged: nothing from here on
            del b[n:n + 2]
        out += b[:n]; del b[:n]
    return out
