; TLC5620 DAC. Controller = engine 0 at row tx (clk, data, load) and engine 1 at row upd (ldac), role A. DAC = row rx (role MON).
; Controller clock 24 MHz: P0 = 1 us, P1 = P0 less the load row, P2 = 1.5 us. Two bytes a word: the 3 upper bits (at the top), the value.
;   Engine 1 finds the end by itself: no rise of clk within 1.5 us after load has gone up = that was the last word, so it pulses ldac.
;   (The host has to have all words in the FIFO by then: 8 bytes at most.)
; DAC clock 60 MHz: 11 bits at the falls of clk (load and ldac must be 1 there), stored in two bytes, the second when load goes up again;
;   then it looks at clk and ldac in turn: a clock = another word, ldac low = end of the message (frame count). A word that isn't 11 bits long is
;   not mended (a chip error counts if load falls early and clk goes on).
.lanes clk data load ldac
.bitorder msb
.period P0 23
.period P1 20
.period P2 35
.errvec.MON idle
       clk=0@A data=0@A load=1@A t=P2
       t=P2
tx:    ld.A t=1 ldc c0,2                          ; stops here after the last word
b3:    clk=1@A data=D@A t=P0
       clk=0@A data=D@A shift t=P0 jnz c0,b3
       clk=1@A data=D@A t=P0
       clk=0@A data=D@A t=P1
       ld.A t=1 ldc c0,8
b8:    clk=1@A data=D@A t=P0
       clk=0@A data=D@A shift t=P0 jnz c0,b8
       load=0@A data=0@A t=P0
       load=1@A t=P1 jmp tx

upd:   ldac=1@A sync=load:rise by=B nowdt
       sync=clk:rise obs=track by=B t=P2
       clk=1@B soft obs=full by=B t=1 jnf upd     ; clk went up: another word
       ldac=0@A t=P0 frame jmp upd

rx:    clk=0@A soft obs=full t=1 jf rx            ; until clk is at rest
idle:  clk=0@A soft obs=full t=1 jf word
       ldac=1@A soft obs=full t=1 jnf idle
       sync=ldac:rise nowdt frame jmp idle
word:  ldc c0,3
r3:    data=D@A load=1@A ldac=1@A shift sync=clk:fall nowdt jnz c0,r3
       st.A ldc c0,8
r8:    data=D@A load=1@A ldac=1@A shift sync=clk:fall nowdt jnz c0,r8
       sync=load:rise nowdt st.A jmp idle
