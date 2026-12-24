"""UART 8N1 at 2 Mbaud with uart.pasm (the general rows, copied unchanged from programs/arm_etmv3, entry 0 both ways). The host packs the streams into the
16-byte frames (that is software in a probe too) and hands over the bytes."""
def pack(m):
    todo = [(s, b) for s, d in m["runs"] for b in d]; now = 0; out = [0xFF, 0xFF, 0xFF, 0x7F]
    while todo:
        frame, low = [], 0
        for k in range(8):                                        # an even place and, but for the last, an odd one
            one, two = (todo + [(0, 0), (0, 0)])[:2]; after = one[0] == now and k < 7 and two[0] != now
            if one[0] != now or after:                            # a change of stream, now or after the next byte
                new = two[0] if after else one[0]; frame.append(new << 1 | 1); low |= after << k
                if k < 7: frame.append(one[1]); todo = todo[1:]
                now = new
            else:
                frame.append(one[1] & 0xFE); low |= (one[1] & 1) << k; todo = todo[1:]
                if k < 7: frame.append(two[1]); todo = todo[1:]
        out += frame + [low]
    return {0: out}
def unpack(rx): return rx[0]
