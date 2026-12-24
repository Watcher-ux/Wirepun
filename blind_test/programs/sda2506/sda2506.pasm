; SDA 2506 EEPROM. One file: controller (role A, from the top) and memory (role B, from `mem`). 4 MHz.
; Controller: first byte 0 = READ, 1 = STORE, then the control word's bytes (data for a STORE, address with CB on top).
; P0 = 20 us (half a clock), P1 = 100 us, P2 = 12 ms.
.lanes ce clk d
.opendrain d
.bitorder lsb
.errvec mem
.period P0 79
.period P1 399
.period P2 47999
      ce=1@A clk=0@A d=1@A ld.A
      d=D@A t=P1                                 ; the pads settle; bit 0 of the first byte is on d for a moment, long before a clock
      d=D@A rb soft t=P0                         ; (d low is not looked at by anyone while clk rests)
      d=1@A rb soft t=1 jnf store                ; still sees the old level: 1 = STORE
      ld.A ldc c0,8 t=P0
rw:   clk=0@A d=D@A t=P0                         ; READ: 8 bits
      clk=1@A d=D@A shift t=P0 jnz c0,rw
      clk=0@A t=P0                               ; CB stays past the falling edge
      d=1@A t=P0 ldc c0,8                        ; let go
      ce=0@A t=P0
rd:   clk=1@A t=P0
      clk=0@A d=D@B shift t=P0 jnz c0,rd         ; the memory's bit
      st.B t=P0
      ce=1@A frame halt
store: ldc c1,2 t=P0
sb:   ld.A ldc c0,8
sw:   clk=0@A d=D@A t=P0
      clk=1@A d=D@A shift t=P0 jnz c0,sw
      clk=0@A t=P0 jnz c1,sb                     ; after the last bit d stays 1 (CB): that is the erase step's level
prog: d=1@A t=P0
      ce=0@A t=P0
      clk=1@A t=P0
      clk=0@A t=P2                               ; erase
      ce=1@A t=P0
      d=0@A t=P1
      ce=0@A t=P0
      clk=1@A t=P0
      clk=0@A t=P2                               ; write
      ce=1@A t=P0
      d=1@A frame halt

; Memory. Bits at the rising edge of clk while ce = 1; every 8 bits a byte goes to the host. A rising edge with ce = 0 means that the
; word is over: after a last bit 0 it is the first clock of a READ, after a 1 (or at rest) a start pulse, which is let go by.
; The host gets the bytes in the order of the wire.
mem:  d=1@B ldc c0,7
rest: ce=1@A d=D@A shift soft sync=clk:rise nowdt jf rest
bit:  d=D@A shift sync=clk:rise nowdt jnz c0,bit
      d=1@A soft sync=clk:fall nowdt st.A jnf mem  ; CB (or D7) = 1
      ldc c0,7
      ce=1@A d=D@A shift soft sync=clk:rise nowdt jnf bit
      ld.B ldc c0,8                              ; READ: the answer
out:  d=D@B shift sync=clk:fall nowdt jnz c0,out
      d=1@B sync=ce:rise nowdt frame jmp mem
