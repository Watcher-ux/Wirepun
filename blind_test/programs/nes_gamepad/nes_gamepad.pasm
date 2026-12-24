; NES gamepad. Role A = the gamepad (row pad): a byte from the host is one poll's answer, first bit (button A) high, 0 = pressed.
; Role MON, row mon = a listener clipped to the cable: hands over each poll's byte, drives nothing.
; No periods needed: every row waits for the console's edges. Not handled: a new latch before the 8th clock (it is not seen until then).
.lanes latch clk data
.bitorder msb
.errvec mon
.errvec.A pad
pad:   data=0@A ld.A ldc c0,7                             ; also the 0 after the 8th clock
       data=D@A shift sync=latch:rise by=B nowdt          ; button A
bit:   data=D@A shift sync=clk:rise by=B nowdt jnz c0,bit
       sync=clk:rise by=B nowdt jmp pad

mon:   sync=latch:fall nowdt ldc c0,8
mbit:  latch=0@B data=D@A shift sync=clk:fall nowdt jnz c0,mbit
       st.A frame jmp mon
