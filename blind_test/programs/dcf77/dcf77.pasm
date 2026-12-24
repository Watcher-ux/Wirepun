; DCF77 second marks, as a receiver module gives them. Role A sends one minute, role B is the clock. 10 kHz: 100 ms = 1000 clocks.
; A second: 100 ms high, 100 ms the bit itself, 800 ms low. The program makes the marks, the missing mark 59 and mark 0 of the next
; minute; the host hands over the 59 bits of the minute in 8 bytes (it works out the three parity bits).
; The clock finds the start by itself: the line low for more than 1.5 s, then a rise. It reads each bit 150 ms after its rise.
; A mark that doesn't come within 1.3 s (watchdog) is an error, and the clock waits for the next minute. If the silence is longer than
; 3 s, the transmitter was off: the mark after it is not taken for the start of a minute.
; Periods. A: P0 100 ms, P1 800 ms less the short rows, P2 1900 ms. B: P0 300 ms (read at half of it), P2 3 s.
.lanes data
.bitorder lsb
.errvec hunt
      data=0@A t=P2 ldc c1,7                     ; sender: end of the minute before
sbyte: data=0@A ld.A
      ldc c0,8
sbit: data=1@A t=P0
      data=D@A shift t=P0
      data=0@A t=P1 jnz c0,sbit
      jnz c1,sbyte
      ld.A
      ldc c0,3
last: data=1@A t=P0                              ; bits 56-58
      data=D@A shift t=P0
      data=0@A t=P1 jnz c0,last
      t=P0                                       ; second 59: no mark
      t=P0
      t=P1
      data=1@A t=P0                              ; mark 0 of the next minute
      data=0@A frame halt

hunt: data=0@A sync=data:any obs=track t=P2 ldc c1,7      ; low for 1.5 s; the row ends at the next rise, or after 3 s
      data=1@A soft obs=full t=1 jnf found
      sync=data:rise nowdt jmp hunt
found: ldc c0,7
      data=D@A shift obs=half t=P0               ; mark 0
      sync=data:rise nowdt jmp rbit              ; no watchdog here: the signal may end after a mark 0
rbyte: ldc c0,8
rnext: sync=data:rise                            ; watchdog on
rbit: data=D@A shift obs=half t=P0 jnz c0,rnext
      st.A jnz c1,rbyte
      ldc c0,3
rl:   sync=data:rise
      data=D@A shift obs=half t=P0 jnz c0,rl
      st.A frame jmp hunt
