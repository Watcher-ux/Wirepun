; DSI (Tridonic), controller (role A) and ballast (role B), the same rows for both. Clock 1 MHz, Te = 833 clocks.
; The program makes rest, start bit, Manchester code and stop; the host hands over the level byte.
; Code as in em4100: the first half of a bit is the bit, the second half an odd parity of that one bit = its opposite (ldc clears the parity).
; Ballast: 1.5 Te after the edge in the middle of a bit it samples the next bit's first half; right after that bit's own middle edge it
; checks for the opposite level. The stop must be 0, else the byte is not stored. No edge for 3 Te inside a frame = error, back to waiting.
; Periods: A: P0 = P2 = Te, P1 = Te less the two short rows. B: P0 = 3 Te (sampled at half of it), P1, P2 short.
.lanes dsi
.bitorder msb
.errvec rest
rest:  dsi=0@A ld.A ldc c0,8                      ; controller: waits for a level, wire at 0
       dsi=0@A t=P0                               ; start bit, low half
       dsi=1@A sync=dsi:rise nowdt t=P2           ; start bit, high half: the first edge
bit:   dsi=D@A shift t=P0 obs=half
       dsi=D@A parodd sync=dsi:any t=P1
       ldc c1,1
       jnz c0,bit
       dsi=0@A t=P0 obs=half st.A frame ldc c0,8  ; stop
stop:  dsi=0@A t=P2 jnz c0,stop
       jmp rest
