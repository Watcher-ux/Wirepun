; Modified Miller, reader to card (ISO 14443 A, 106 kbit/s): start, bytes LSB first with odd parity, end. The program makes all of it
; but the CRC bytes. One frame per start of the engines.
; Wires: data; helper h (own pads only) carries each bit so that the program can branch on it: the row after "h=D" lets go of
; nothing but looks (rb, soft, one clock) while the old level is still there, so the flag is "the bit was 0".
; helper e tells the second engine (tail) that engine 0 waits for a byte after a parity bit 0. If none comes, the frame is over and
; tail adds the pause of the end bit. After a parity bit 1 the end bit has no pause: the line just stays high.
; A bit is 566 clocks: P0 (150, a pause) + 3 + 6 + P1 (124) + P0 (150) + P2 (133).
.lanes data h e
.bitorder lsb
.errvec init
.errvec.B tail

init: data=1@A h=1@A e=1@A ld.A
      ldc c0,9
      data=0@A h=0@A t=P0 jmp see            ; start: Z, counts as a 0
s1:   data=1@A h=D@A shift t=P0 jmp see      ; bit after a 1: no pause at its start
s0:   data=D@A h=D@A shift t=P0              ; bit after a 0: pause at its start if it is a 0 (Z)
see:  data=1@A h=1@A rb soft
      jf zero
      data=1@A t=P1                          ; a 1: pause at half (X)
      data=0@A t=P0
      data=1@A t=P2 jnz c0,s1
      data=1@A h=D@A parodd t=P0             ; parity bit after a 1
      data=1@A h=1@A rb soft
      jf pzero
pone: data=1@A t=P1 ldc c0,8
      data=0@A t=P0
      data=1@A ld.A t=P2 jmp s1
zero: data=1@A t=P1
      data=1@A t=P0
      data=1@A t=P2 jnz c0,s0
      data=D@A h=D@A parodd t=P0             ; parity bit after a 0
      data=1@A h=1@A rb soft
      jnf pone
pzero: data=1@A e=0@A ld.A t=P1
      data=1@A e=1@A t=P0 ldc c0,8
      data=1@A t=P2 jmp s0
; second engine, role B, on the same pads. P1/2 = past the end of the ld.A row, P2 = the rest of the bit
tail: e=1@A soft sync=e:fall nowdt t=P1 obs=half
      jnf tail
      data=1@B by=B t=P2
      data=0@B by=B t=P0                     ; end of communication: Z
      data=1@B by=B jmp tail
