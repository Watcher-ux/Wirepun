; EM4205/EM4305 downlink: Write Word or Login as stops in a 125 kHz field. One file: reader (engines 0, 1), tag's receiver (engines 0, 1).
; Reader, 3 MHz, 24 clocks a field cycle (T). Engine 1 (row field) makes the field all the time, engine 0 (row 0) the command: low wins.
; A bit is two rows: 18 T of 1, then 14 T of the bit itself: a 0 pulls the field down, a 1 leaves it on. Engine 0 changes in the middle of a low
; half, so the field's cycles stay whole. The host hands over command, address, data and column byte; the program makes the row parities,
; the leading and the last 0, the stops and the field's times. It tells a Login from a Write Word by the command's last bit (left on helper h).
; Afterwards the wire stays 0 (engine 0 holds it down). One command per start of the engines.
.lanes data h s
.bitorder lsb
.errvec idle
.period P0 431
.period P1 335
.period P2 425
      data=0@A ld.A
      ldc c0,28
on:   data=1@A t=P0 jnz c0,on                ; 504 T of field
      data=0@A t=P1                          ; first stop: 4 x 14 T
      data=0@A t=P1
      data=0@A t=P1
      data=0@A t=P1
      data=1@A t=P0 ldc c1,4                 ; leading 0
      data=0@A t=P1 ldc c0,3
cm:   data=1@A t=P0                          ; command, 3 bits
      data=D@A h=D@A shift t=P1 jnz c0,cm
      data=1@A
      h=1@A rb soft                          ; still sees the last command bit: flag = it was 0
      t=P2 jnf by                            ; 18 T in all
      data=D@A pareven t=P1 ld.A             ; Write Word: address, 6 bits
      data=1@A t=P0 ldc c0,6
ab:   data=D@A shift t=P1 jnz c0,ab1
      data=1@A t=P0 jmp by
ab1:  data=1@A t=P0 jmp ab
by:   data=D@A pareven t=P1 ld.A             ; parity of what came before, then a data byte
      data=1@A t=P0 ldc c0,8
bb:   data=D@A shift t=P1 jnz c0,bb1
      data=1@A t=P0 jnz c1,by
      data=D@A pareven t=P1 ld.A             ; the last data byte's parity, then the columns
      data=1@A t=P0 ldc c0,8
cb:   data=D@A shift t=P1 jnz c0,cb1
      data=1@A t=P0
      data=0@A t=P1 ldc c0,84                ; last 0
en:   data=1@A t=P0 jnz c0,en                ; 1512 T of field
      data=0@A halt
bb1:  data=1@A t=P0 jmp bb
cb1:  data=1@A t=P0 jmp cb

field: data=0@A t=P0                         ; P0 = half a cycle
car:  data=1@A t=P0
      data=0@A t=P0 jmp car

; Receiver, 6 MHz, 48 clocks a cycle. Engine 0 (role B) counts field cycles: a stop is a 0, 32 cycles without one a 1. Every stop starts the count
; again, so the other clock hardly matters. A row waits for the next rise or P0 = 0.93 T; the next row sees which. h = the bit, s = strobe.
bits: h=0@B s=0@B
rest: s=0@B sync=data:rise nowdt
      ldc c0,32
z:    sync=data:rise t=P0 obs=track
      data=1@A soft obs=full jf zero
      s=0@B jnz c0,z
      h=1@B
      s=1@B ldc c0,32
      jmp z
zero: h=0@B
      s=1@B
      s=0@B jmp rest
; Engine 1 (MON) takes the bits apart. A command starts after at least 10 ones (the field was on), a 0 (first stop) and the leading 0.
; Row parities and the last 0 are checked; a wrong one gives an error and a wait for the next command. The host checks the columns.
idle: ldc c1,10
i1:   h=1@B soft sync=s:rise nowdt jf idle
      jnz c1,i1
i2:   h=1@B soft sync=s:rise nowdt jnf i2
      h=0@B soft sync=s:rise nowdt jf idle
      ldc c0,3
c:    h=D@B shift sync=s:rise nowdt jnz c0,c
      h=1@B soft obs=full t=P0 jnf lg        ; h stays until the next strobe
      h=D@B pareven sync=s:rise nowdt st.B
      ldc c0,6
a:    h=D@B shift sync=s:rise nowdt jnz c0,a
lg:   h=D@B pareven sync=s:rise nowdt st.B
      ldc c1,4
d:    ldc c0,8
dd:   h=D@B shift sync=s:rise nowdt jnz c0,dd
      h=D@B pareven sync=s:rise nowdt st.B
      jnz c1,d
      ldc c0,8
k:    h=D@B shift sync=s:rise nowdt jnz c0,k
      h=0@B sync=s:rise nowdt st.B frame jmp idle
