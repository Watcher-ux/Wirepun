; PWM with an 8-bit duty value, 976.6 Hz, both ways. One file.
;
; Output (30 MHz, tick = 120 clocks, two engines in role A on one pad, low wins). Engine 1 (row per) runs the period: helper p goes up, and O clocks
; later it lets data up. Engine 0 (row out) sees p, stops holding data low and goes through the 8 bits of the value: bit k set = 2^k ticks,
; every bit costs 9 clocks besides, set or not. O is exactly that fixed part, so data is high for value x 120 clocks.
; No value in the FIFO: engine 0 keeps data at 0.
;
; Input (20 MHz, tick = 80 clocks). Engines 0 and 1 (role B, same rows) take the periods in turn, 0 the first, 1 the second, ...
; One look in the middle of every tick, c0 counts the ticks. After the fall the loop goes on to the end of the period, with c1 then = value + 1.
; That number becomes a byte in 8 halving passes (from stepper_motor), with helper h as the source of 0s and 1s. It always happens
; right after the period's end, so the two engines never use h at the same time.
.lanes data h p
.bitorder lsb
out:  data=0@A ld.A
      sync=p:rise by=B nowdt
      data=1@A
      h=D@A shift ldc c0,1
      h=1@A rb soft t=1 jf b1
w0:   t=P0 jnz c0,w0
b1:   h=D@A shift ldc c0,2
      h=1@A rb soft t=1 jf b2
w1:   t=P0 jnz c0,w1
b2:   h=D@A shift ldc c0,4
      h=1@A rb soft t=1 jf b3
w2:   t=P0 jnz c0,w2
b3:   h=D@A shift ldc c0,8
      h=1@A rb soft t=1 jf b4
w3:   t=P0 jnz c0,w3
b4:   h=D@A shift ldc c0,16
      h=1@A rb soft t=1 jf b5
w4:   t=P0 jnz c0,w4
b5:   h=D@A shift ldc c0,32
      h=1@A rb soft t=1 jf b6
w5:   t=P0 jnz c0,w5
b6:   h=D@A shift ldc c0,64
      h=1@A rb soft t=1 jf b7
w6:   t=P0 jnz c0,w6
b7:   h=D@A shift ldc c0,128
      h=1@A rb soft t=1 jf out
w7:   t=P0 jnz c0,w7
      jmp out
per:  data=0@A p=0@A t=P1
pl:   data=0@A p=1@A t=P0
      data=1@A p=0@A t=P1 jmp pl

second: sync=data:rise nowdt
      t=P2 obs=full
in:   sync=data:rise nowdt ldc c1,1
      ldc c0,0
m:    data=1@A soft t=P0 obs=full jf low
      jnz c0,m
low:  jnz c1,low2                                ; the rest of the period: c1 = 1 - (256 - value)
low2: t=P1 obs=full jnz c0,low
      ldc c0,1
c0x:  jnz c0,c0y
c0y:  jnz c1,c0z
      h=0@B by=B jmp c0w
c0z:  jnz c1,c0x
      h=1@B by=B
c0w:  h=D@A shift obs=full
      ldc c1,129
c1x:  jnz c1,c1y
c1y:  jnz c0,c1z
      h=1@B by=B jmp c1w
c1z:  jnz c0,c1x
      h=0@B by=B
c1w:  h=D@A shift obs=full
      ldc c0,1
c2x:  jnz c0,c2y
c2y:  jnz c1,c2z
      h=0@B by=B jmp c2w
c2z:  jnz c1,c2x
      h=1@B by=B
c2w:  h=D@A shift obs=full
      ldc c1,129
c3x:  jnz c1,c3y
c3y:  jnz c0,c3z
      h=1@B by=B jmp c3w
c3z:  jnz c0,c3x
      h=0@B by=B
c3w:  h=D@A shift obs=full
      ldc c0,1
c4x:  jnz c0,c4y
c4y:  jnz c1,c4z
      h=0@B by=B jmp c4w
c4z:  jnz c1,c4x
      h=1@B by=B
c4w:  h=D@A shift obs=full
      ldc c1,129
c5x:  jnz c1,c5y
c5y:  jnz c0,c5z
      h=1@B by=B jmp c5w
c5z:  jnz c0,c5x
      h=0@B by=B
c5w:  h=D@A shift obs=full
      ldc c0,1
c6x:  jnz c0,c6y
c6y:  jnz c1,c6z
      h=0@B by=B jmp c6w
c6z:  jnz c1,c6x
      h=1@B by=B
c6w:  h=D@A shift obs=full
      ldc c1,129
c7x:  jnz c1,c7y
c7y:  jnz c0,c7z
      h=1@B by=B jmp c7w
c7z:  jnz c0,c7x
      h=0@B by=B
c7w:  h=D@A shift obs=full st.A
      h=1@B by=B
      t=P2 obs=full frame jmp in                 ; past the start of the other engine's period, then wait for the own one
