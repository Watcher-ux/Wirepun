; 93LC66B on Microwire, any instruction. One file: controller = two engines at tx and end (role A), memory = two engines at rx and w2 (role B). 60 MHz.
; CONTROLLER
;   tx   start bit, then the 10 instruction bits (its host's first byte and the top 2 bits of the second), then whole bytes as long as there are any:
;        the word to be written, or 00 for each byte to be read, which is what si carries there. It keeps what comes back on so (st.B, words only).
;        FIFO empty = the instruction is over: it stands still with sk and si low.
;   end  sk quiet for 4 us: it pulls cs low (low wins over tx's 1) until the next start bit. tx sees by that that its next byte starts a new instruction.
;   P0 = low half (500 ns), P1 + P2 = high half, so is taken about 400 ns after the rise. end: P1 = 4 us, half of it longer than the longest clock (1.3 us, between bytes).
; MEMORY
;   rx   finds the start bit, takes op and address, and from them alone knows what follows: 16 bits (WRITE, write all), nothing, or a READ: then it
;        sends the dummy 0 and the first word. It lets go of so 0.15 us after cs falls or the next clock comes.
;   w2   gets the second word (if there is one), counts the clocks and sends it from clock 28 on, until cs falls.
;   A bit is looked at a second time 3 clocks after it was taken (branches): 70 ns after the rise, si is steady for 100.
; Not handled: a READ of more than two words; a new instruction for tx sooner than 5 us after the last one.
.lanes cs sk si so
.opendrain so
.bitorder msb
.errvec rx
tx:    cs=0@A sk=0@A si=0@A ld.A ldc c0,8
new:   cs=0@A sk=0@A si=0@A t=P0
       cs=0@A si=1@A t=P0                          ; the start bit; `end` lets go of cs
       cs=1@A t=P0
       sk=1@A t=P0                                 ; clock 1
ta:    sk=0@A si=D@A t=P0
       sk=1@A si=D@A shift t=P1
       sk=1@A t=P2 jnz c0,ta
       sk=0@A ld.A ldc c0,2
tb:    sk=0@A si=D@A t=P0
       sk=1@A si=D@A shift t=P1
       sk=1@A t=P2 jnz c0,tb
tw:    sk=0@A si=0@A ld.A ldc c0,8                 ; no byte left: it stands here
       cs=1@A rb soft t=P2 jf new                  ; cs is low: a new instruction
tc:    sk=0@A si=D@A t=P0
       sk=1@A si=D@A shift t=P1
       sk=1@A so=D@B shift t=P2 jnz c0,tc
       sk=0@A si=0@A st.B jmp tw

end:   cs=D@B sync=sk:rise by=B nowdt              ; lets go of cs
       sync=sk:rise obs=track by=B t=P1            ; starts again at every clock, ends in silence
       cs=0@A t=1
       sync=si:rise by=B nowdt jmp end

rx:    so=1@B sync=cs:rise nowdt
rs:    si=1@A soft sync=sk:rise nowdt jf rs
       si=D@A shift sync=sk:rise nowdt             ; opcode
       si=1@A soft obs=full t=1 jf r0
       si=D@A shift sync=sk:rise nowdt ldc c0,6
       si=1@A soft obs=full t=1                    ; flag: 10 = READ, else 11 = ERASE
r1:    si=D@A shift sync=sk:rise nowdt jnz c0,r1   ; A7 to A2
       st.A
       si=D@A shift sync=sk:rise nowdt jf rd
       si=D@A shift sync=sk:rise nowdt
       st.A frame jmp rx
r0:    si=D@A shift sync=sk:rise nowdt ldc c0,6
       si=1@A soft obs=full t=1 jnf r2             ; 01 = WRITE, flag 0
       si=D@A shift sync=sk:rise nowdt ldc c0,4    ; 00: A7, A6 say which
       si=0@A soft obs=full t=1 jf r3
       si=D@A shift sync=sk:rise nowdt
       si=1@A soft obs=full t=1 jmp r2             ; 01 = write all: flag 0
r3:    si=D@A shift sync=sk:rise nowdt             ; 1x: no data, flag 1
r2:    si=D@A shift sync=sk:rise nowdt jnz c0,r2
       st.A ldc c1,2
       si=D@A shift sync=sk:rise nowdt
       si=D@A shift sync=sk:rise nowdt
       st.A jf ro
rw:    ldc c0,8
rv:    si=D@A shift sync=sk:rise nowdt jnz c0,rv
       st.A jnz c1,rw
ro:    frame jmp rx
rd:    si=D@A so=0@B shift sync=sk:rise nowdt      ; clock 11: A0 in, dummy bit out
       st.A ldc c1,2
re:    ld.B ldc c0,8
rf:    so=D@B shift sync=sk:rise nowdt jnz c0,rf
       jnz c1,re
       sync=sk:fall nowdt
rh:    cs=1@A sk=0@A soft obs=full t=1 jnf rh      ; D0 stays until cs falls or the next clock comes
       so=1@B frame jmp rx

w2:    so=1@B ld.B ldc c1,2                        ; stands here if there is no second word
       sync=cs:rise nowdt ldc c0,26
ws:    si=1@A soft sync=sk:rise nowdt jf ws
wc:    sync=sk:rise nowdt jnz c0,wc                ; clocks 2 to 27
wb:    ldc c0,8
wd:    so=D@B shift sync=sk:rise nowdt jnz c0,wd
       jnz c1,wl
       sync=cs:fall nowdt
       so=1@B jmp w2
wl:    ld.B jmp wb
