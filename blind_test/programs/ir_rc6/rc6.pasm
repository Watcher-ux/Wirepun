; RC-6 mode 0, remote (role A) and set behind the infrared receiver (role B), the same rows for both. Clock 2.25 MHz, unit t = 1000 clocks.
; The lane is inverted (inv): 1 here = mark = 0 on the wire. Seen that way a bit is "itself, then its opposite", as in RC-5 (rows from ir_rc5):
; first half D, second half odd parity of that one bit; ldc clears the parity.
; Leader, start bit, mode 000, the double toggle bit and the end are the program's; the host gives toggle (one bit), address, command.
; Set: checks the leader at 1, 3 and 5 t and in its space, then samples each first half 1.5 t after the middle edge of the bit before
; (2.5 t after the toggle's) and checks the opposite level right after the middle edge. Anything else is an error, back to waiting.
; Periods: A: P0 = t, P1 = t less the short rows, P2 = 2 t. B: P0 = 3 t (sampled at half of it), P1 = 1 t, P2 = 2 t; watchdog 3 t.
.lanes ir
.bitorder msb
.errvec rest
rest:  ir=0@A ld.A ldc c1,3
       ir=1@A sync=ir:rise nowdt t=P2 obs=full        ; leader, 6 t
       ir=1@A t=P2 obs=full
       ir=1@A t=P2 obs=half
       ir=0@A sync=ir:fall t=P0                       ; space, 2 t
       ir=0@A t=P0 obs=half
       ir=1@A sync=ir:rise t=P0                       ; start bit 1
       ir=0@A sync=ir:fall t=P0
mode:  ir=0@A t=P0 obs=half                           ; 000
       ir=1@A sync=ir:rise t=P0 jnz c1,mode
       ir=D@A t=P0                                    ; toggle bit, first half 2 t
       ir=D@A shift t=P0 obs=half
       ir=D@A parodd sync=ir:any t=P0
       t=P1 obs=full
       ld.A sta ldc c0,8
b1:    ir=D@A shift t=P0 obs=half                     ; address
       ir=D@A parodd sync=ir:any t=P1
       ldc c1,1
       jnz c0,b1
       ld.A sta ldc c0,8
b2:    ir=D@A shift t=P0 obs=half                     ; command
       ir=D@A parodd sync=ir:any t=P1
       ldc c1,1
       jnz c0,b2
       ir=0@A t=P0 obs=half st.A frame ldc c0,8       ; end; the remote then rests for 8 t more
quiet: ir=0@A t=P0 obs=edge jnz c0,quiet
       jmp rest
