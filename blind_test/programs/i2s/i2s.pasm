; I2S, 16-bit stereo, two sample pairs. One file: source (role A, row 0) and receiver (role MON, row rx). 49.152 MHz: sck 1.536 MHz, 48 kHz.
; Source: 3 clocks with ws = 1, one with ws = 0, then 4 words; ws turns with the last bit of each word. A half bit is P0 + 1 = 16 clocks.
; Afterwards everything stays at 0 until the host brings the next 8 bytes; then it starts again with the 3 clocks.
; Receiver: waits for a clock with ws = 1, then for ws = 0; the next clock has the first bit. It follows sck and checks ws at every clock.
; A word is stored only when all its 16 bits are there and ws turned with the last one. A stream that goes on is read on without a gap.
.lanes sck ws sd
.bitorder msb
.errvec rx
.period P0 15
.period P1 9
      sck=0@A ws=1@A sd=0@A
idle: sck=0@A sd=0@A ld.A
      sck=0@A ws=1@A ldc c1,2
      ldc c0,3
pre:  sck=0@A t=P0
      sck=1@A t=P0 jnz c0,pre
      sck=0@A ws=0@A t=P0 ldc c0,7
      sck=1@A t=P0
l1:   sck=0@A ws=0@A sd=D@A t=P0                ; left, high byte
      sck=1@A sd=D@A shift t=P0 jnz c0,l1
      sck=0@A sd=D@A t=P0 ldc c0,7
      sck=1@A sd=D@A ld.A t=P0
l2:   sck=0@A sd=D@A t=P0                       ; left, low byte
      sck=1@A sd=D@A shift t=P0 jnz c0,l2
      sck=0@A ws=1@A sd=D@A t=P0 ldc c0,7
      sck=1@A sd=D@A ld.A t=P0
r1:   sck=0@A sd=D@A t=P0                       ; right, high byte
      sck=1@A sd=D@A shift t=P0 jnz c0,r1
      sck=0@A sd=D@A t=P0 ldc c0,7
      sck=1@A sd=D@A ld.A t=P0
r2:   sck=0@A sd=D@A t=P0                       ; right, low byte
      sck=1@A sd=D@A shift t=P0 jnz c0,r2
      sck=0@A ws=0@A sd=D@A t=P0 ldc c0,7
      sck=1@A sd=D@A jnz c1,more                ; 6 + 10 clocks
      t=P1 jmp idle
more: ld.A t=P1 jmp l1

rx:   ws=1@A soft sync=sck:rise nowdt jf rx
r0:   ws=0@A soft sync=sck:rise nowdt jf r0
w:    ldc c0,7
      ws=0@A sd=D@A shift soft sync=sck:rise nowdt jf r0    ; ws = 1 here: a new start instead of a left word
a1:   ws=0@A sd=D@A shift sync=sck:rise jnz c0,a1
      ldc c0,7
a2:   ws=0@A sd=D@B shift sync=sck:rise jnz c0,a2
      ws=1@A sd=D@B shift sync=sck:rise
      st.A ldc c0,8
      st.B
b1:   ws=1@A sd=D@A shift sync=sck:rise jnz c0,b1
      ldc c0,7
b2:   ws=1@A sd=D@B shift sync=sck:rise jnz c0,b2
      ws=0@A sd=D@B shift sync=sck:rise
      st.A
      st.B frame jmp w
