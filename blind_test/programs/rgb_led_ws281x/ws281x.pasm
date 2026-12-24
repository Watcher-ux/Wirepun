; WS281x LED string, 800 kbit/s. One program, both ways: A = controller, B = LED string or tester. 60 MHz.
; A bit is three rows: high, D, low. An empty FIFO holds the wire at 0, which is the reset time.
; Controller periods: P0 = 24 clocks (0.40 us), P1 = 24, P2 = 25; 6 clocks more of low after each byte.
; Listener: waits for the rise, then P1/2 = where the bit is read, 0.60 us after the rise.
.lanes din
.bitorder msb
idle: din=0@A ld.A ldc c0,8
high: din=1@A sync=din:rise nowdt t=P0
      din=D@A shift t=P1 obs=half
      din=0@A t=P2 jnz c0,high
      din=0@A st.A frame jmp idle
