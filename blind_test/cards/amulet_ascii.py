"""Amulet Technologies LCD module, ASCII protocol: one message is one "set variable" command from the host, UART 115200 baud 8N1, and the display's ACK.

Documents: Amulet support page "set a UART byte" (https://amulettechnologies.com/?p=8906: opcode D5 and ASCII hex, D0..DF from the master, E0..EF replies of the slave), GEMstudio User's
Guide (https://www.amulettechnologies.com/wp-content/uploads/2021/10/Users_Guide.pdf: "Slave Response Type"), UART overview TN-001 (up to 115200 baud, 25-character strings).
The word and string formats and the byte F0 for ACK are taken from sigrok's decoder; 8N1 and the time the display takes to answer are general knowledge.

WIRES  both rest at 1
    rx    host to display        tx    display to host
BYTES  start bit 0, 8 data bits least significant first, stop bit 1; 8.68 us a bit. Allowed: each level at least 0.97 bits; the two ends' clocks may differ by 2 %. Bytes may follow each
  other at once; pauses between them are allowed (keep them under 1 ms).
COMMAND on rx, one of
    D5 aa vv            set byte variable: number (address) and 8-bit value
    D6 aa vvvv          set word variable: number and 16-bit value, high byte first
    D7 aa text 00       set string variable: number, then the characters as they are, then one byte 00
  The opcode is one byte. aa and the values are ASCII hex, one character (0-9, A-F, upper case) per 4 bits, high nibble first: aa is two bytes, vv two, vvvv four.
  So D5 commands are 5 bytes long, D6 commands 7, and D7 commands end with the first 00. There is no checksum. Text characters are 20..7E.
ANSWER on tx  the display is set to "ACK Only" (a documented setting): after every complete command it sends the single byte F0. It starts between 0.5 bit times and 1 ms after the end of the
  command's last stop bit; nominal 200 us. It has to know where the command ends, but the answer is always the same byte. (The factory setting echoes the command with E5..E7 instead.)

m = the command's bytes, a list of 5 to 12 numbers: 40 % byte, 30 % word, 30 % string with 1 to 8 characters; everything random.
TALK    the chip is the host: it sends the command. The display's ACK follows; the host has nothing to do with it but let it pass.
LISTEN  the chip is the display: it hands over the command and sends the ACK.
rx = all bytes of the command, opcode and closing 00 included, as they came. The ACK is not among them.
    Example: set byte variable 00 to FF: D5 30 30 46 46, answer F0. rx = D5 30 30 46 46.
READER  sigrok's uart decoder prints every byte in hex on both wires and framing warnings; its amulet_ascii decoder prints the opcode's name, each address digit and character, address, value and
  the ACK. LEFT OUT because that decoder stops with a Python error on correct ones (names that are not defined): all "get" commands and the replies to byte and word gets, array and page
  commands, drawing. They are the same kind of bytes on the same wires."""
ID, WIRES, IDLE = "amulet_ascii", ["rx", "tx"], {"rx": 1}
STACK = "uart:rx={rx}:tx={tx}:baudrate=115200,amulet_ascii"
SHOW = "uart=rx-data:tx-data:rx-warnings:tx-warnings,amulet_ascii=field:bit:warning:sbv:swv:ssv:ack:nack"
BIT = 1e9 / 115200
LIMITS = [("rx", None, BIT * .97, None), ("tx", None, BIT * .97, None)]
CLOCK_ERROR = 0.02
WAYS = ("talk", "listen")
CAP = ""
LISTENER_DRIVES = ["tx"]
def message(rng):
    k, a = rng.random(), list(b"%02X" % rng.randrange(256))
    if k < .4: return [0xD5] + a + list(b"%02X" % rng.randrange(256))
    if k < .7: return [0xD6] + a + list(b"%04X" % rng.randrange(65536))
    return [0xD7] + a + [rng.randrange(0x20, 0x7F) for _ in range(rng.randint(1, 8))] + [0]
def bits(m): return 8 * (len(m) + 1)
def rx(m): return m
def lines_alone(m):
    a, v = bytes(m[1:3]).decode(), bytes(m[3:]).decode(); op = m[0]
    name = "Command: " + {0xD5: "Set byte variable (SBV)", 0xD6: "Set word variable (SWV)", 0xD7: "Set string variable (SSV)"}[op]
    after = [[name], ["Address high nibble: " + a[0]], ["Address low nibble: " + a[1], "Address: 0x" + a]] + [[] if op < 0xD7 else [c] for c in v]
    after[-1] = ["Value: 0x" + v, name] if op == 0xD5 else ["Value: 0x" + v.lower(), name] if op == 0xD6 else ["NULL", "Value: " + v[:-1], name]
    return [x for b, y in zip(m, after) for x in y + ["%02X" % b]]
def lines(m): return lines_alone(m) + ["Command: Acknowledgment (ACK)"] * 2 + ["F0"]
def duration(m): return BIT * (10 * len(m) + 10 + 10) + 1_300_000
class Partner:
    """The display: reads rx as a UART and answers a complete command with F0, 200 us after its last stop bit."""
    def __init__(s, m): s.got, s.t0, s.now, s.old = [], None, [], 1
    def see(s, ns, w):
        while s.t0 is not None and len(s.now) < 10 and ns >= s.t0 + (len(s.now) + .5) * BIT: s.now.append(s.old)       # the level just before this moment
        act = []
        if len(s.now) == 10:
            if s.now[0] == 0 and s.now[9] == 1: s.got.append(sum(b << i for i, b in enumerate(s.now[1:9])))
            end = s.t0 + 10 * BIT; s.t0, s.now = None, []
            if s.got and len(s.got) == {0xD5: 5, 0xD6: 7}.get(s.got[0]) or len(s.got) > 3 and s.got[0] == 0xD7 and s.got[-1] == 0:
                s.got = []; act = [(end - ns + 200_000 + i * BIT, {"tx": x}) for i, x in enumerate([0] + [0xF0 >> i & 1 for i in range(8)] + [1])]
        if s.t0 is None and s.old and not w["rx"]: s.t0 = ns
        s.old = w["rx"]; return act
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5 * BIT, []
    for b in m:
        for x in [0] + [b >> i & 1 for i in range(8)] + [1]: out.append((t, {"rx": x})); t += BIT
    return out
