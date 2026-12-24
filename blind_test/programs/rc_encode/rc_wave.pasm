; PT2262 encoder, the wave: 4 code words of 24 pulses and a sync pulse. A code bit is two pulses, short or long; pulse = 1 S high,
; 2 S high or low as the data bit says, 1 S low. Bits come from three memory engines (rc_memory.pasm) over the wire `b`: this
; engine asks with `rq` at each rising edge and looks at `b` in the window of the byte it is at. S = 350 us = 1400 clocks at 4 MHz.
; P0 = S/4, P1 = S, P2 = 2 S. One key press per start of the engines.
.lanes data rq b go
.period P0 349
.period P1 1399
.period P2 2799
       data=0@A rq=1@A
       sync=go:fall by=B nowdt                   ; three bytes loaded
       sync=go:fall by=B nowdt
       sync=go:fall by=B nowdt
       ldc c1,4 t=P2                             ; the last memory engine finds its first bit
word:  ldc c0,8                                  ; byte 0: its window is quarter 2 of the high time
bit0:  data=1@A rq=0@A t=P0
       data=1@A rq=1@A b=1@B soft t=P0
       data=1@A rq=1@A t=P0
       data=1@A rq=1@A t=P0 jf z0
       data=1@A t=P2 jmp l0                      ; 1: high for two more S
z0:    data=0@A t=P2                             ; 0: low
l0:    data=0@A t=P1 jnz c0,bit0
       ldc c0,8                                  ; byte 1: its window is quarter 3 of the high time
bit1:  data=1@A rq=0@A t=P0
       data=1@A rq=1@A t=P0
       data=1@A rq=1@A b=1@B soft t=P0
       data=1@A rq=1@A t=P0 jf z1
       data=1@A t=P2 jmp l1                      ; 1: high for two more S
z1:    data=0@A t=P2                             ; 0: low
l1:    data=0@A t=P1 jnz c0,bit1
       ldc c0,8                                  ; byte 2: its window is quarter 4 of the high time
bit2:  data=1@A rq=0@A t=P0
       data=1@A rq=1@A t=P0
       data=1@A rq=1@A t=P0
       data=1@A rq=1@A b=1@B soft t=P0 jf z2
       data=1@A t=P2 jmp l2                      ; 1: high for two more S
z2:    data=0@A t=P2                             ; 0: low
l2:    data=0@A t=P1 jnz c0,bit2
       data=1@A t=P1 ldc c0,31                   ; sync: 1 S high, 31 S low
low:   data=0@A t=P1 jnz c0,low
       jnz c1,word
       data=0@A frame halt
; Note on reading: all pads have pull-ups, so before the engines start `data` is at 1 and its first edge is a fall. sigrok's rc_encode
; reader takes the first edge it sees for the start of a word and misreads the first word; words 2 to 4 it reads right.
