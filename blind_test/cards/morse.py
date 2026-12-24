"""Morse code: one message is a short text of 1 to 8 characters, one or two words, sent by machine at 20 words a minute.

Documents: Recommendation ITU-R M.1677-1, International Morse code (its earlier text at https://www.johndcook.com/ITU_Morse_Code.pdf has the same signs and lengths).
The speed is from general knowledge: "words a minute" counts the word PARIS, 50 units, so a unit is 1200 / 20 = 60 ms. The recommendation gives no tolerance;
the 10 % below is this card's.

WIRE  data: the key. 1 = tone on (key down), 0 = off. Rest: 0. Driven by the sender only. The tone itself is not on the wire.
LENGTHS, in units of 60 ms (60 000 us)
    dot                                      1 unit on       60 ms
    dash                                     3 units on     180 ms
    between the signals of one character     1 unit off      60 ms
    between two characters                   3 units off    180 ms
    between two words                        7 units off    420 ms (instead of the 3; a space in the text is this and nothing else)
  Every length within 10 % when talking. After the last character the line stays off.
CHARACTERS  CODE below, . = dot, - = dash, sent from left to right. All letters and figures and the punctuation marks of the recommendation; not in it: the accented e and the
  procedure signs (error, wait and so on), which aren't text. Characters have 1 to 6 signals. Upper and lower case are the same in Morse; m has upper case.

m = the text, a str: characters of CODE, at most one space, never first or last. Length 1 to 8, space included. Letters are more frequent than figures, figures more than marks.
  Example: "K 5" -> -.- (7 units off) .....  = on 3, off 1, on 1, off 1, on 3, off 7, on 1, off 1, on 1, off 1, on 1, off 1, on 1, off 1, on 1.
There is no checksum.
TALK    the chip is the sender. It must have begun within 100 ms; the time for the longest text is there.
LISTEN  the chip is the receiver, it only listens. The line is off for 300 ms, then the text comes, then it stays off for 1.2 s (20 units).
        The speed is known (20 words a minute, 1 % off at most). The receiver need not mark the end of the text.
rx = the text in ASCII, one byte a character, upper case, a space (20) between two words. Example: "K 5" -> 4B 20 35.

sigrok (told that a unit is 0.06 s) prints every character, in lower case, and after each word the whole word. The quotation mark comes out as a pair of curly quotes with a space, the
apostrophe as a curly one. It rounds lengths to whole units and drops a tone that is neither 1 nor 3 units long. It joins words with less than 5 units between them, but doesn't
complain about a pause of, say, 2 units; that would still be wrong."""
ID, WIRES, IDLE = "morse", ["data"], {"data": 0}
STACK, SHOW = "morse:data={data}:timeunit=0.06", "morse=letter:word"
UNIT = 60_000_000
LIMITS = [("data", 1, UNIT * .9, UNIT * 3.3), ("data", 0, UNIT * .9, UNIT * 7.7)]
CLOCK_ERROR = 0.01
WAYS = ("talk", "listen")
CAP = ""
CODE = {"A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..", "M": "--",
        "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.", "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
        "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.", "0": "-----",
        ".": ".-.-.-", ",": "--..--", ":": "---...", "?": "..--..", "'": ".----.", "-": "-....-", "/": "-..-.", "(": "-.--.", ")": "-.--.-", '"': ".-..-.", "=": "-...-",
        "+": ".-.-.", "@": ".--.-."}
def message(rng):
    def char(): r = rng.random(); return rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ" if r < .6 else "0123456789" if r < .8 else ".,:?'-/()\"=+@")
    s = [char() for _ in range(rng.randint(1, 8))]
    if len(s) > 2 and rng.random() < .6: s[rng.randrange(1, len(s) - 1)] = " "
    return "".join(s)
def bits(m): return 8 * len(m)
def lines(m):
    out = []
    for word in m.split(" "):
        c = [{"'": "\u2019", '"': "\u201c \u201d"}.get(x, x.lower()) for x in word]; out += c + ["".join(c)]
    return out
def rx(m): return list(m.encode())
def units(m):
    """The whole wave as [(level, units)], beginning with the first tone and ending with the last."""
    out = []
    for word in m.split(" "):
        for j, x in enumerate(word):
            if out: out.append((0, 3 if j else 7))
            for i, s in enumerate(CODE[x]): out += [(0, 1)] * (i > 0) + [(1, 3 if s == "-" else 1)]
    return out
def duration(m): return (5 + sum(n for _, n in units(m)) + 20) * UNIT
# ---- the reference signal: not shown to the program writer ----
def reference(m):
    t, out = 5 * UNIT, []
    for lev, n in units(m): out.append((t, {"data": lev})); t += n * UNIT
    return out + [(t, {"data": 0})]
