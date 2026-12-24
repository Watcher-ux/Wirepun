; Quadrature (Gray code) from a rotary encoder. Encoder: engines 0 and 1, role A, 1 MHz. Counter: engines 0 and 1, role B, 24 MHz.
; d0 and d1 are NRZI lanes (line_code 3): a D of 0 turns the wire over, whatever its level. `x=D@A pareven` with a cleared parity is that 0.
;
; Encoder. The host sends one byte a stretch: direction (bit 0, 1 = backwards), then the number of steps (6 bits), low bit first.
; In one direction the wires change in turn; at a turning point the wire that changed last changes again. So the program needs only to
; know whose turn it is, and that is its place in the rows: everything is there twice, n0 (d0 is next) and n1.
; The number isn't counted down: each of its bits, if set, is 1 or 1, 2, 4, 8, 16 pairs of steps. The first direction picks the first
; wire; after that the directions alternate, so the other direction bits are passed over. Engine 1 beats the time (tick, 500 us).
; The program branches on a bit by putting it on h and reading it back in the next row. FIFO empty = the shaft stands still.
; One movement per start: the position is taken to be 0 at the start.
.lanes d0 d1 tick h
.bitorder lsb
      d0=0@A d1=0@A h=1@A ld.A
      h=D@A shift
      h=1@A rb soft jf m0                        ; mismatch = 0 = forwards
      jmp m1
n0:   ld.A                                       ; a turning point: d0 is next
      h=D@A shift
m0:   h=D@A shift
      h=1@A rb soft jf e0
      ldc c1,1                                   ; one step
      d0=D@A pareven sync=tick:any by=B nowdt
      jmp e1
e0:   h=D@A shift
      h=1@A rb soft jf e01
      ldc c0,1
l00:  d0=D@A pareven sync=tick:any by=B nowdt
      d1=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l00
e01:  h=D@A shift
      h=1@A rb soft jf e02
      ldc c0,2
l01:  d0=D@A pareven sync=tick:any by=B nowdt
      d1=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l01
e02:  h=D@A shift
      h=1@A rb soft jf e03
      ldc c0,4
l02:  d0=D@A pareven sync=tick:any by=B nowdt
      d1=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l02
e03:  h=D@A shift
      h=1@A rb soft jf e04
      ldc c0,8
l03:  d0=D@A pareven sync=tick:any by=B nowdt
      d1=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l03
e04:  h=D@A shift
      h=1@A rb soft jf n1
      ldc c0,16
l04:  d0=D@A pareven sync=tick:any by=B nowdt
      d1=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l04
      jmp n1
n1:   ld.A                                       ; a turning point: d1 is next
      h=D@A shift
m1:   h=D@A shift
      h=1@A rb soft jf e1
      ldc c1,1                                   ; one step
      d1=D@A pareven sync=tick:any by=B nowdt
      jmp e0
e1:   h=D@A shift
      h=1@A rb soft jf e11
      ldc c0,1
l10:  d1=D@A pareven sync=tick:any by=B nowdt
      d0=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l10
e11:  h=D@A shift
      h=1@A rb soft jf e12
      ldc c0,2
l11:  d1=D@A pareven sync=tick:any by=B nowdt
      d0=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l11
e12:  h=D@A shift
      h=1@A rb soft jf e13
      ldc c0,4
l12:  d1=D@A pareven sync=tick:any by=B nowdt
      d0=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l12
e13:  h=D@A shift
      h=1@A rb soft jf e14
      ldc c0,8
l13:  d1=D@A pareven sync=tick:any by=B nowdt
      d0=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l13
e14:  h=D@A shift
      h=1@A rb soft jf n0
      ldc c0,16
l14:  d1=D@A pareven sync=tick:any by=B nowdt
      d0=D@A pareven sync=tick:any by=B nowdt
      jnz c0,l14
      jmp n0
tick: tick=0@A t=P0
      tick=1@A t=P0 jmp tick

; Counter. Engine 0 looks at the wires in turn: `x=D@A pareven soft` sets the flag if x has NOT changed since the last look.
; The wire expected next = one more step in this direction, the other one = a turning point. Its place in the rows holds direction (f, b)
; and expected wire (0, 1). Counters only go down: forwards c1 holds -position, backwards c0 holds +position; the free one counts the
; looks up to 5 ms without a step. Moving a count into the other counter turns its sign: (c0, c1) = (0, v) -> (-v, 0).
; At a turning point, and at the end, it moves +position once with tick low, 12 clocks a pass. Engine 1 counts that time in step with
; it, makes a byte of the count (halving, as in stepper_motor of this test) and stores it. The longest turn takes 9300 clocks, 0.39 ms, and no
; step is lost while it lasts. P0 = one look, P1 = settling time at the start.
count: tick=1@B obs=full t=P1
      ldc c0,0
      d0=D@A d1=D@A obs=full
i0:   d0=D@A pareven soft obs=full
      jnf fc1
      d1=D@A pareven soft obs=full
      jf i0
      jmp bc0
fc0:  jnz c1,fd0                                ; count a step, d0 is next
fd0:  ldc c0,0
fp0:  d0=D@A pareven soft obs=full
      jnf fc1
      d1=D@A pareven soft obs=full t=P0
      jnf ft0
      jnz c0,fp0
      jmp fend
fc1:  jnz c1,fd1                                ; count a step, d1 is next
fd1:  ldc c0,0
fp1:  d1=D@A pareven soft obs=full
      jnf fc0
      d0=D@A pareven soft obs=full t=P0
      jnf ft1
      jnz c0,fp1
      jmp fend
ft1:  tick=0@A soft obs=full                      ; tick reads 1: flag = bc1 comes next
ft0:  ldc c0,0
fm:  jnz c0,fmx
fmx: jnz c1,fm
      tick=0@B by=B
fn:  jnz c1,fnx
fnx: jnz c0,fn
      tick=1@B by=B
fo:  jnz c0,fox
fox: jnz c1,fo
      jf bc1
      jmp bc0
bc0:  jnz c0,bd0                                ; count a step, d0 is next
bd0:  ldc c1,0
bp0:  d0=D@A pareven soft obs=full
      jnf bc1
      d1=D@A pareven soft obs=full t=P0
      jnf bt0
      jnz c1,bp0
      jmp bend
bc1:  jnz c0,bd1                                ; count a step, d1 is next
bd1:  ldc c1,0
bp1:  d1=D@A pareven soft obs=full
      jnf bc0
      d0=D@A pareven soft obs=full t=P0
      jnf bt1
      jnz c1,bp1
      jmp bend
bt1:  tick=0@A soft obs=full                      ; tick reads 1: flag = fc1 comes next
bt0:  ldc c1,0
      tick=0@B by=B
bn:  jnz c1,bnx
bnx: jnz c0,bn
      tick=1@B by=B
      jf fc1
      jmp fc0
fend: ldc c0,0
fq:  jnz c0,fqx
fqx: jnz c1,fq
bend: ldc c1,0
      tick=0@B by=B
bq:  jnz c1,bqx
bqx: jnz c0,bq
      tick=1@B by=B halt

byte: h=1@B by=B ldc c1,1
      sync=tick:fall nowdt
bl:   jnz c1,bm
bm:   tick=0@A soft obs=full jnf bl               ; c1 = 256 - position
; Each pass halves one counter into the other, and where the count ends gives the bit, low bit first.
      ldc c0,129
b0x:  jnz c0,b0y
b0y:  jnz c1,b0z
      h=1@B by=B jmp b0w
b0z:  jnz c1,b0x
      h=0@B by=B
b0w:  h=D@A shift obs=full
      ldc c1,1
b1x:  jnz c1,b1y
b1y:  jnz c0,b1z
      h=0@B by=B jmp b1w
b1z:  jnz c0,b1x
      h=1@B by=B
b1w:  h=D@A shift obs=full
      ldc c0,129
b2x:  jnz c0,b2y
b2y:  jnz c1,b2z
      h=1@B by=B jmp b2w
b2z:  jnz c1,b2x
      h=0@B by=B
b2w:  h=D@A shift obs=full
      ldc c1,1
b3x:  jnz c1,b3y
b3y:  jnz c0,b3z
      h=0@B by=B jmp b3w
b3z:  jnz c0,b3x
      h=1@B by=B
b3w:  h=D@A shift obs=full
      ldc c0,129
b4x:  jnz c0,b4y
b4y:  jnz c1,b4z
      h=1@B by=B jmp b4w
b4z:  jnz c1,b4x
      h=0@B by=B
b4w:  h=D@A shift obs=full
      ldc c1,1
b5x:  jnz c1,b5y
b5y:  jnz c0,b5z
      h=0@B by=B jmp b5w
b5z:  jnz c0,b5x
      h=1@B by=B
b5w:  h=D@A shift obs=full
      ldc c0,129
b6x:  jnz c0,b6y
b6y:  jnz c1,b6z
      h=1@B by=B jmp b6w
b6z:  jnz c1,b6x
      h=0@B by=B
b6w:  h=D@A shift obs=full
      ldc c1,1
b7x:  jnz c1,b7y
b7y:  jnz c0,b7z
      h=0@B by=B jmp b7w
b7z:  jnz c0,b7x
      h=1@B by=B
b7w:  h=D@A shift obs=full
      st.A
      frame jmp byte
