"""<Entry>: <what one message is, at what speed, from which document>.          Copy to cards/<id>.py. Examples: trial/cards/."""
ID, WIRES, IDLE = "id", ["data"], {"data": 1}             # wire names in sigrok's words; IDLE: what the card drives at rest, None = let go
STACK, SHOW = "decoder:data={data}", "decoder=class"      # sigrok-cli's -P and -A. List 2: "rtl_433 ook -R <number>" and the JSON keys to compare
LIMITS = [("data", None, 1000, None)]                     # (wire, level or None, shortest ns, longest ns or None)
CLOCK_ERROR = 0.01                                        # how far off the sender's clock may be when the chip listens
WAYS = ("talk", "listen")                                 # leave one out only if the protocol has no use for it, and say why here
CAP = ""                                                  # a reason that caps the score at PARTIAL, for the entries marked "slow only"
def message(rng): ...                                     # a random message
def bits(m): ...                                          # how many bits it has, checksums included, each field rounded up to whole bytes
def lines(m): ...                                         # what the outside reader must print
def rx(m): ...                                            # the bytes a listener must hand the host
def duration(m): ...                                      # ns, with some rest before and after
def reference(m): ...                                     # the card's own signal: [(ns, {wire: 0, 1 or None})]
# def lines_alone(m)   if the reader prints something else with no chip on the wires (nobody acknowledges)
# class Partner        the other party when the chip talks, if the protocol needs an answer: see trial/cards/i2c.py
