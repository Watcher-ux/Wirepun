"""Bytes as they are. The device's host loads the answer beforehand (what the memory or register holds); loading it later only delays the answer.
After a talk run engine 2 holds the bytes of the instruction and of the answer (the card doesn't ask for them)."""
def pack(m): return {0: list(m["send"])}
def listen_pack(m): return {0: list(m["reply"])} if m["reply"] else {}
def unpack(rx): return rx[0]
