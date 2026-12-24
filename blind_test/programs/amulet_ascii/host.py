"""The command's bytes as they are, both ways. The display's ACK (F0) is made by the program; when talking, engine 1 puts it into its receive FIFO."""
def pack(m): return {0: m}
def unpack(rx): return rx[0]
