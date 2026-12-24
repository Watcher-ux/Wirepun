; TDM audio, 8 x 16 bits, two frames. 60 MHz. One program both ways, no byte passes the host during the message:
; Talk: two engines run the same rows in step. Role A makes clock, frame and the data of frame 1, role B the data of frame 2,
; so each has its 16 bytes in the FIFO before the start. A bit is a low row (4 clocks) and a high row (6): 6 MHz, 46.9 kHz frames.
.lanes clock frame data
.bitorder msb
.period P0 3
.period P1 5
      clock=0@A frame=0@A data=0@A ld.A obs=full soft t=P0
      ld.B ldc c0,3 obs=full t=P0
pre:  clock=0@A t=P0 obs=full soft                         ; 3 clocks before the frame sync
      clock=1@A t=P1 obs=full soft jnz c0,pre
      clock=0@A frame=1@A t=P0 obs=full soft ldc c1,15
      clock=1@A t=P1 obs=full soft ldc c0,7
a:    clock=0@A frame=0@A data=D@A t=P0 obs=full soft      ; frame 1, bytes 1 to 15
      clock=1@A data=D@A shift t=P1 obs=full soft jnz c0,a
      clock=0@A data=D@A t=P0 obs=full soft ldc c0,7
      clock=1@A data=D@A ld.A t=P1 obs=full soft jnz c1,a
al:   clock=0@A frame=0@A data=D@A t=P0 obs=full soft      ; byte 16: the next frame sync goes with its last bit
      clock=1@A data=D@A shift t=P1 obs=full soft jnz c0,al
      clock=0@A frame=1@A data=D@A t=P0 obs=full soft ldc c0,7
      clock=1@A data=D@A t=P1 obs=full soft ldc c1,15
b:    clock=0@A frame=0@A data=D@B t=P0 obs=full soft      ; frame 2, the same with party B's data
      clock=1@A data=D@B shift t=P1 obs=full soft jnz c0,b
      clock=0@A data=D@B t=P0 obs=full soft ldc c0,7
      clock=1@A data=D@B ld.B t=P1 obs=full soft jnz c1,b
bl:   clock=0@A frame=0@A data=D@B t=P0 obs=full soft
      clock=1@A data=D@B shift t=P1 obs=full soft jnz c0,bl
      clock=0@A data=D@B t=P0 obs=full soft
      clock=1@A data=D@B t=P1 obs=full soft
      clock=0@A data=0@A obs=full soft halt
; Listen (MON): looks at frame at every rising edge; the edge after the one that finds it 1 has the first bit. Engine 0 starts at
; `one` and takes frame 1, engine 1 at `two`: it lets one frame sync go by. In an endless stream each takes every other frame.
two:  frame=1@A soft sync=clock:rise nowdt jf two
one:  frame=1@A soft sync=clock:rise nowdt jf one
      ldc c1,16
byte: ldc c0,7
bit:  data=D@A shift sync=clock:rise jnz c0,bit
      data=D@A shift sync=clock:rise st.A jnz c1,byte
      frame jmp one
