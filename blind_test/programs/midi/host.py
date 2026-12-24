"""The MIDI message's bytes as they are, both ways (general uart.pasm of arm_etmv3, unchanged)."""
def pack(m): return {0: list(m)}
def unpack(rx): return rx[0]
