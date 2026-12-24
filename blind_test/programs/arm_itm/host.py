"""UART 8N1 at 2 Mbaud with uart.pasm (the general rows, copied unchanged from programs/arm_etmv3, entry 0 both ways). The host hands over the packets' bytes."""
def pack(m): return {0: [b for p in m for b in p]}
def unpack(rx): return rx[0]
