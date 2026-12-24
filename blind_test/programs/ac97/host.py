"""Packs tag and slots 1 to 4 of a frame into 12 bytes and back; the program makes the rest. listen_pack: the input frame, all of it known to the
codec beforehand (converter samples, answer to an earlier read)."""
def join(tag, slots):
    v = tag
    for x in slots: v = v << 20 | x
    return list(v.to_bytes(12, "big"))
def pack(m): return {0: join(0x9801, [m["read"] << 19 | m["reg"] << 12, m["data"] << 4, m["left"], m["right"]])}
def listen_pack(m):
    r, v = m["status"] or (0, 0)
    return {0: join(0xF800 if m["status"] else 0x9800, [r << 12, v << 4, m["in_left"], m["in_right"]])}
def unpack(rx):
    v = int.from_bytes(bytes(rx[0][2:12]), "big"); s = [v >> 20 * i & 0xFFFFF for i in (3, 2, 1, 0)]
    return [s[0] >> 12, s[1] >> 12, s[1] >> 4 & 255] + [b for x in s[2:] for b in x.to_bytes(3, "big")] + rx[0][12:]
