; RC-5, remote (role A) and set behind the infrared receiver (role B), the same rows for both. Clock 1 MHz, half a bit T = 889 clocks.
; The program makes rest, both start bits, the two-phase code and the end; the host hands over 12 bits: toggle, address, command.
; Code as in dsi/em4100: first half = the bit, second half = odd parity of that one bit = its opposite (ldc clears the parity).
; Set: 1.5 T after the edge in the middle of a bit it samples the next bit's first half, and right after that bit's middle edge checks
; for the opposite level. After the last bit the wire must be 1. No edge for 3 T inside a frame = error, back to waiting.
; Periods: A: P0 = P2 = T, P1 = T less the two short rows. B: P0 = 3 T (sampled at half of it), P1, P2 short.
.lanes ir
.bitorder msb
.errvec rest
rest:  ir=1@A ld.A ldc c0,8                       ; remote: waits for the key, wire at 1
       ir=1@A t=P2
       ir=1@A t=P2                                ; first half of start bit 1 looks like rest
       ir=0@A sync=ir:fall nowdt t=P2             ; start bit 1
       ir=1@A t=P0 obs=half                       ; start bit 2
       ir=0@A sync=ir:fall t=P2
b1:    ir=D@A shift t=P0 obs=half                 ; toggle, address, 2 bits of the command
       ir=D@A parodd sync=ir:any t=P1
       ldc c1,1
       jnz c0,b1
       ld.A sta ldc c0,4 
b2:    ir=D@A shift t=P0 obs=half                 ; 4 bits of the command
       ir=D@A parodd sync=ir:any t=P1
       ldc c1,1
       jnz c0,b2
       ir=1@A t=P0 obs=half st.A frame ldc c0,80  ; end; the remote then rests for 80 halves
quiet: ir=1@A t=P2 jnz c0,quiet
       jmp rest
