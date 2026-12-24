; T55xx downlink: one write command as gaps in a 125 kHz field. One file: reader (engines 0 and 1), tag's receiver (engine 0).
; Reader, 3 MHz, 24 clocks a field cycle (Tc). Engine 1 makes the field all the time; engine 0 makes the gaps by pulling the wire low
; (low wins). Both run in step: engine 0 pulls and lets go in the middle of a low half, and all its paths are whole Tc.
; A bit: field on for 24 Tc, 32 Tc more if it is a 1, then a gap of 10 Tc. Helper h carries the bit, so that the program can branch on it.
; An empty FIFO stalls engine 0 with the field on. Engine 1 sees the gaps with rb; about 750 cycles after the last one it stops the field.
; Commands have 38 or 70 bits, both 6 more than whole bytes: the first byte has 6 bits. One command per start of the engines.
.lanes data h
.bitorder msb
      data=1@A h=1@A ld.A
      ldc c0,12
on:   t=P1 jnz c0,on                         ; 384 Tc of field
      data=0@A t=P2 ldc c0,6                 ; start gap: 20 Tc
      data=0@A t=P2 
bit:  data=1@A h=D@A shift t=P0
      h=1@A rb soft jf gap                   ; still sees D: the flag means 0
      t=P1
gap:  data=0@A t=P2 jnz c0,bit
      data=1@A ld.A ldc c0,8                 ; these rows: 1 Tc
      ldc c1,5
w:    jnz c1,w
      jmp bit

field: data=0@A t=P0
car:  data=1@A t=P0 rb soft jf seen
      data=0@A t=P0 jnz c0,car
      data=1@A t=P0 ldc c0,250
      data=0@A t=P0 jnz c1,car
      data=0@A halt
seen: data=0@A t=P0 ldc c0,250               ; in a gap: count again
      data=1@A t=P0 ldc c1,3
      data=0@A t=P0 jmp car

; Tag, role B, 6 MHz, P0 = 1.2 Tc. Counts field cycles after each gap: a row waits for the next rise or P0, the next row sees which.
; No more after 40 cycles: 0. No more after 40 to 80: 1. More than 80: not a bit; the next gap is a start gap.
; The bit itself is taken from the wire: a 1 while the field is high after 40 cycles, a 0 in the gap.
idle: sync=data:rise t=P0 obs=track
      data=1@A soft obs=full jf sgap
      jmp idle
sgap: ldc c1,6
rest: sync=data:rise nowdt
      ldc c0,40
z:    sync=data:rise t=P0 obs=track
      data=1@A soft obs=full jf zero
      jnz c0,z
      data=D@A shift obs=full ldc c0,40
o:    sync=data:rise t=P0 obs=track
      data=1@A soft obs=full jf cnt
      jnz c0,o
      jmp idle
zero: data=D@A shift obs=full
cnt:  jnz c1,rest
      st.A frame
      ldc c1,8
      jmp rest
