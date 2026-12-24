"""The host adds the CRC-32 (sending), takes it off (receiving) and works out the GoodCRC's header and CRC.
Preamble, SOP, 4b5b, BMC, EOP and the pause before the answer come from the program."""
import zlib
def with_crc(m): return list(m) + list(zlib.crc32(bytes(m)).to_bytes(4, "little"))
def turns(b): return {0: b[0::2], 3: b[1::2]}        # two engines send the bytes in turn
def pack(m): return turns(with_crc(m))
def listen_pack(m):
    h = m[0] | m[1] << 8
    return turns(with_crc((0x0001 | h & 0x0EC0 | ~h & 0x0120).to_bytes(2, "little")))
def unpack(rx): return rx[3][:-4]
