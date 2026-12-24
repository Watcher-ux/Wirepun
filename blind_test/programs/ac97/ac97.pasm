; AC-link, one frame. One file: controller (role A, row 0) and codec (role B, row cod). 48 MHz; both follow BIT_CLK, which neither makes, so
; any clock up to about 2 MHz works. Changes come after a rising edge, samples at the falling edge.
; The host hands over the slots that carry something: tag and slots 1 to 4, 96 bits = 12 bytes, each way. The program makes sync (16 clocks,
; from one clock before the first bit), the bit timing, the empty slots 5 to 12 and the rest level.
; Controller: a frame starts 3 clocks after its bytes are there. It also stores the 12 bytes that come in on `in`.
; Codec: needs its 12 bytes before the frame (what the converter and the last read gave); it hands over the 12 bytes from `out`.
; Not handled: frames without a gap, a sync that comes too early.
.lanes clk syn out in
.bitorder msb
idle: syn=0@A out=0@A ld.A
      ldc c0,3
w:    sync=clk:rise by=B nowdt jnz c0,w
      syn=1@A sync=clk:rise by=B ldc c0,8                    ; clock 0
t1:   out=D@A sync=clk:rise by=B                             ; tag, first byte
      out=D@A in=D@B shift sync=clk:fall by=B jnz c0,t1
      st.B ldc c0,7
      ld.A
t2:   out=D@A sync=clk:rise by=B                             ; second byte
      out=D@A in=D@B shift sync=clk:fall by=B jnz c0,t2
      syn=0@A out=D@A sync=clk:rise by=B ldc c0,8            ; its last bit: sync goes down
      out=D@A in=D@B shift sync=clk:fall by=B ldc c1,10
      st.B
m:    ld.A
b:    out=D@A sync=clk:rise by=B                             ; slots 1 to 4
      out=D@A in=D@B shift sync=clk:fall by=B jnz c0,b
      st.B ldc c0,8
      jnz c1,m
      out=0@A sync=clk:rise by=B ldc c0,159                  ; slots 5 to 12
z:    sync=clk:rise by=B jnz c0,z
      sync=clk:rise by=B frame jmp idle

cod:  in=0@B ld.B
      ldc c1,12
cz:   syn=0@A soft sync=clk:fall nowdt jf cz
      ldc c0,8
cs:   syn=1@A soft sync=clk:fall nowdt jf cs                 ; clock 0
cb:   in=D@B sync=clk:rise
      in=D@B out=D@A shift sync=clk:fall jnz c0,cb
      st.A ldc c0,8
      jnz c1,cm
      in=0@B sync=clk:rise frame jmp cod
cm:   ld.B jmp cb
