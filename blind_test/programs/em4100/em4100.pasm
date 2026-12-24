; EM4100 tag string: 9 ones, 50 data and row parity bits, 4 column parity bits, stop 0, Manchester. One program, both ways.
; A = tag, B = reader. The first half of a bit is the bit (D). The second half is its opposite: a parodd row after one shift
; since the last clear (ldc clears the parity flop) carries NOT(bit). So this parity row is the Manchester code, not a parity.
; Reader: F waits 3/4 bit from the last mid-bit edge and samples the first half of the next bit, M waits for that bit's mid edge
; and checks that the level after it is the opposite.
; Reader periods: P0 = 1.5 bit (sampled at half of it). Tag periods: P0, P2 = half a bit, P1 = half a bit less the short rows.
; The row parity and column parity bits are made and checked by the host (host.py); the engine sees 54 bits.
.lanes data
.bitorder msb
.errvec copy

rest: data=1@A t=P2                                     ; tag powers up
copy: data=1@A t=P0 obs=half                            ; header bit 1
      data=0@A sync=data:fall nowdt t=P2
      data=1@A ld.A ldc c0,8                            ; no more bytes: the tag stops here, line high
h:    data=1@A t=P0 obs=half                            ; header bits 2-9
      data=0@A sync=data:fall nowdt t=P2 jnz c0,h
      ldc c0,8
b0:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b0
      ld.A sta ldc c0,8
b1:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b1
      ld.A sta ldc c0,8
b2:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b2
      ld.A sta ldc c0,8
b3:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b3
      ld.A sta ldc c0,8
b4:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b4
      ld.A sta ldc c0,8
b5:   data=D@A shift t=P0 obs=half
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b5
      ld.A sta ldc c0,6
b6:   data=D@A shift t=P0 obs=half                      ; last 2 row bits and the 4 column parity bits
      data=D@A parodd sync=data:any t=P1
      ldc c1,1
      jnz c0,b6
      st.A frame
      data=0@A t=P0 obs=half                            ; stop bit
      data=1@A sync=data:rise t=P1 jmp copy
