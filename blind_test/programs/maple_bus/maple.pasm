; SEGA Maple bus, 2 Mbit/s, 60 MHz. One file: talk (engine 0), its ending (engine 1), and the peripheral that listens.
; Talk: P0 = 10 clocks, one phase; P1 = 14 clocks, for two edges in a row on one wire; P2 = 8 clocks.
; The number of bytes isn't known to the program: when the FIFO is empty, engine 0 stalls with both wires let go and helper h low.
; Engine 1 takes B over (at 0) whenever h falls; if h is still low some clocks later, it sends the end pattern.
; One frame per start of the engines (listening: any number).
.lanes a b h
.bitorder msb
      a=1@B b=1@B soft h=1@A ld.A
      a=0@A b=1@A t=P1 ldc c0,4              ; start pattern: B falls four times while A = 0
st:   b=0@A t=P1
      b=1@A t=P1 jnz c0,st
      a=1@A ldc c0,4
one:  a=1@A t=P0                             ; bits 1, 3, 5, 7: data B, clock A
two:  b=D@A shift t=P0
      a=0@A t=P0
      b=1@A t=P0                             ; bits 2, 4, 6, 8: data A, clock B
      a=D@A shift t=P0
      b=0@A t=P0 jnz c0,one
      a=1@A h=0@A                            ; next byte's first phase, or the end pattern's
      a=1@B b=1@B soft ld.A
      a=1@A b=0@A h=1@A t=P2 ldc c0,4
      jmp two

tail: a=1@B b=1@B soft                            ; engine 1, role A too
      b=0@A sync=h:fall by=B nowdt
      h=1@B soft by=B t=P0 obs=half jnf tail ; h is back: there was another byte
      a=1@A b=1@A t=P1
      b=0@A t=P1
      a=0@A t=P1
      a=1@A t=P1
      a=0@A t=P1
      a=1@A t=P1
      b=1@A t=P1
      a=1@B b=1@B soft halt

; Listener, role B. P0/2 = where a clock wire must be back at 1: at the first bit of a byte B = 0 there means end pattern.
wait: sync=b:rise nowdt
idle: sync=a:fall nowdt                      ; start pattern
      ldc c0,4
cnt:  sync=b:rise nowdt jnz c0,cnt
      sync=a:rise nowdt
byte: ldc c0,4
bits: b=D@A shift sync=a:fall nowdt
      b=1@A soft t=P0 obs=half jf wait
      a=D@A shift sync=b:fall nowdt jnz c0,bits
      st.A frame jmp byte
