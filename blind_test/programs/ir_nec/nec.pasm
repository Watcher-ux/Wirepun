; NEC infrared remote, both ways. Remote: engines 0 and 1 (role A, 3.02 MHz). TV behind a receiver module: engine 0, role B, 1 MHz.
;
; Remote. Engine 0 starts each burst with a short low on `ir` and keeps the time between bursts; engine 1 (carrier) sees the fall
; and makes the burst: cycles of 79 clocks, 26 low and 53 high, 21 of them, or 342 if it finds helper h low in the third.
; Helper h also carries each data bit for a moment, so that engine 0 can branch on it. h only changes while the carrier has `ir`
; low, from the second cycle on: this entry's reader takes any change on another pad for a change of ir.
; T = 43 cycles = 1.125 ms. A 0 lasts T, a 1 2 T. A byte and its inverse take the same time whatever they are, so the 108 ms
; between codes are a fixed wait. Bytes from the host: the four of the code, then the number of repeat codes (1 to 3).
; Engine 0: P0 = one cycle, P1 = T - 94 clocks, P2 = T. Engine 1: P0 = low, P1 = high, P2 = what is left of the first low.
.lanes ir h
.bitorder lsb
.errvec tv
      ir=1@A h=1@A ld.A
      ir=0@A                                     ; leader: 12 T
      ir=0@A ldc c1,4
      ir=1@A t=P0
      h=0@A t=P0                                 ; long burst, please
      h=0@A t=P0
      h=0@A t=P0
      h=1@A t=P1 ldc c0,11
lead: t=P2 jnz c0,lead
byte: ldc c0,8
bit:  ir=0@A
      ir=0@A
      ir=1@A t=P0
      h=D@A shift
      h=1@A rb soft jf z                         ; still sees D: the flag means 0
      t=P2
z:    t=P1 jnz c0,bit
      ld.A jnz c1,byte                           ; the fifth byte is the number of repeats
      ir=0@A ldc c1,3                            ; stop burst. Meanwhile c1 = number of repeats: 3 less the weights of the 0 bits
      ir=0@A
      ir=1@A t=P0
      h=D@A shift
      h=1@A rb soft jnf two
      jnz c1,two
two:  t=P0
      h=D@A shift
      h=1@A rb soft jnf wait
      jnz c1,one
one:  jnz c1,wait
wait: ldc c0,36
gap:  t=P2 jnz c0,gap                            ; 36 T from the stop burst
rep:  ir=0@A                                     ; repeat code: 10 T, short burst, 86 T
      ir=0@A
      ir=1@A t=P0
      h=0@A t=P0
      h=0@A t=P0
      h=0@A t=P0
      h=1@A t=P1 ldc c0,9
rl:   t=P2 jnz c0,rl
      ir=0@A
      ir=0@A
      ir=1@A t=P1 ldc c0,85
rgap: t=P2 jnz c0,rgap
      jnz c1,rep
      frame halt

carrier: ir=1@A sync=ir:fall by=B nowdt
      ir=0@A t=P2 ldc c1,3
      ir=1@A t=P1
      ir=0@A t=P0
      ir=1@A t=P1
      ir=0@A t=P0 ldc c0,18
      ir=1@A h=0@B soft t=P1 jnf long
short: ir=0@A t=P0
      ir=1@A t=P1 jnz c0,short
      jmp carrier
long: ir=0@A t=P0                                ; 18 + 1 + 2 x 160 more
      ir=1@A t=P1 jnz c0,long
      ir=0@A t=P0 ldc c0,159
      ir=1@A t=P1 jnz c1,long
      jmp carrier

; TV. Long burst: still low 4 ms after its start. After its end, 2.55 ms later: pause = code, low = repeat code.
; A bit is read 0.87 ms after the end of its burst: 1 = still pause, 0 = already the next burst (that one's end is the next bit's start).
; c0 and c1 are both loaded before a byte, because an ldc clears the parity: byte and inverse together have eight 1s, an odd
; number is an error. (h isn't driven here; the pull-up makes it the 1 that the parity row compares with.)
; The TV can't know that a repeat code was the last one until 100 ms later, so it hands over the count so far after each repeat code.
; That byte is put together from ir itself, which is known to be 0 in a burst and 1 in a pause.
; P0/2 = 0.87 ms, P1/2 = 4 ms, P2/2 = 2.55 ms
tv:   ir=0@A sync=ir:fall nowdt t=P1 obs=half soft jf tv
      ir=1@A sync=ir:rise nowdt t=P2 obs=half soft jf tv
code: ldc c0,8
      ldc c1,8
a:    ir=D@A shift sync=ir:rise nowdt t=P0 obs=half jnz c0,a
      st.A
an:   ir=D@A shift sync=ir:rise nowdt t=P0 obs=half jnz c1,an
      h=D@A parodd obs=full
      ldc c0,8
      ldc c1,8
c:    ir=D@A shift sync=ir:rise nowdt t=P0 obs=half jnz c0,c
      st.A
cn:   ir=D@A shift sync=ir:rise nowdt t=P0 obs=half jnz c1,cn
      h=D@A parodd obs=full frame
r1:   ir=0@A sync=ir:fall nowdt t=P1 obs=half soft jf r1
      ir=D@A shift sync=ir:rise nowdt ldc c0,7   ; first repeat: 1 (pause) and seven 0s (short burst) = 01
      ir=1@A t=P2 obs=half soft jnf code         ; still pause: a new key press
o1:   ir=D@A shift obs=full jnz c0,o1
      st.A
r2:   ir=0@A sync=ir:fall nowdt t=P1 obs=half soft jf r2
      ir=D@A shift obs=full ldc c0,6             ; second: 0 (long burst), 1, six 0s = 02
      ir=D@A shift sync=ir:rise nowdt
      ir=1@A t=P2 obs=half soft jnf code
o2:   ir=D@A shift obs=full jnz c0,o2
      st.A
r3:   ir=0@A sync=ir:fall nowdt t=P1 obs=half soft jf r3
      ir=D@A shift sync=ir:rise nowdt ldc c0,6   ; third: 1, 1, six 0s = 03. More are not counted.
      ir=D@A shift obs=full
      ir=1@A t=P2 obs=half soft jnf code
o3:   ir=D@A shift obs=full jnz c0,o3
      st.A jmp tv
