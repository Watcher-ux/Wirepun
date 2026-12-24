"""The host works out CRC_A. Parity bits, start, end and the pauses come from the program."""
def crc_a(data):
    c = 0x6363
    for b in data:
        for i in range(8): c = c >> 1 ^ (0x8408 if (c ^ b >> i) & 1 else 0)
    return [c & 255, c >> 8]
def pack(m): return {0: m + crc_a(m)}
def unpack(rx): return rx[1]
