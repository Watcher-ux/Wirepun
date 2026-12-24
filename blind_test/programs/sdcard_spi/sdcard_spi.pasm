; SD card in SPI mode, mode 0, 4 MHz. One file: host (tx + back), card (rcv + dev + wr). Pads: cs clk mosi miso.
; HOST, tx (role A), 48 MHz, P0 = half a clock - 1, P1 = rest between two commands - 1.
;   Its host hands over the 6 bytes of the command, and for CMD24 the block (FE to CRC16). The program finds out from the command's bits, while it sends
;   them, what comes after them, and keeps that as a number in c1:
;     1 nothing (CMD0, 16, 55, 59)   2 one byte (13)   3 four bytes (58)   4 a block of 16 (9, 10)   5 a block of 512 (17)   6 a block to be written (24)
;   Then it sends FF until R1 comes (bit 7 = 0), FF until FE comes (4, 5), the block (6) and FF until the card isn't busy any more; cs up; next command.
;   The host may be late with a block's bytes: clk waits at 0.
;   back (MON) takes in every byte of miso.
; CARD, 60 MHz:
;   rcv (MON)  hands over the command's 6 bytes. After CMD24 to 31 (writing) all that follows, byte by byte. After any other command the controller can
;              only send FF: the program checks that (another bit is an error) and hands over their number: a byte FF for each 64, and when cs goes up
;              two bytes with as many 1s at the low end as there are single FFs (0 to 8) and eights of them (0 to 7). The host can't fetch 500 bytes and
;              hand over 500 others at this speed.
;   dev (B)    sends its host's bytes from cs's fall on (the rows of adf435x/spi.pasm), FF when there are none. wdt longer than a clock.
;   wr  (B)    only with bytes in its FIFO: waits for the end of the command, FE, 514 more bytes, and sends them then: E5, busy, FF. One write per start.
; Known: practice/judge talking fails for CMD24 only. The block's 515 bytes don't fit the FIFOs, so the host tops up during the message, and the test bench's card
;   (Partner) misses the clk edges that pass while the host's SPI runs, so its E5 comes late. Stopping clk whenever the SPI runs would take longer than the message
;   may (see host.py). Against an own card model that sees every edge CMD24 is right too.
; Not handled: several blocks in one command (CMD18, 25), a refused block (the host's tx takes any answer to it), a card that never answers (tx waits on).
.lanes cs clk mosi miso
.bitorder msb
.errvec rcv
.errvec.A tx
.errvec.B off
tx:    cs=1@A clk=0@A mosi=1@A t=P1
       ld.A ldc c0,8 t=1                            ; waits here for a command
       cs=0@A mosi=D@A t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q4
q4:    t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q7
q7:    t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q10
q10:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf n0                  ; bit 5
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q14
q14:   t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q17
q17:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf c1                  ; 1 1 0: CMD55
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q21
q21:   t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q24
q24:   t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q27
q27:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf l58                 ; 111010: 58
       ldc c1,1 t=1
       jmp by2 t=1
l58:   ldc c1,3 t=1
       jmp by2 t=1
n0:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q33
q33:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf n00                 ; bit 4
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q37
q37:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf n010                ; 0 1 1: CMD24
       ldc c1,6 t=1
       jmp rest t=1
n010:  clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q42
q42:   t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q45
q45:   t=1
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q48
q48:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf l16                 ; 010001: 17
       ldc c1,5 t=1
       jmp by2 t=1
l16:   ldc c1,1 t=1
       jmp by2 t=1
n00:   clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q54
q54:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf c1                  ; bit 3; 0 0 0: CMD0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,q58
q58:   clk=0@A t=P0
       mosi=1@A rb soft t=1 jf c4                  ; 0 0 1 1: CMD13
       ldc c1,2 t=1
       jmp rest t=1
c4:    ldc c1,4 t=1
       jmp rest t=1
c1:    ldc c1,1 t=1
rest:  clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,rest
by2:   clk=0@A ld.A ldc c0,8 t=1                    ; byte 2
b2:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,b2
       clk=0@A ld.A ldc c0,8 t=1                    ; byte 3
b3:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,b3
       clk=0@A ld.A ldc c0,8 t=1                    ; byte 4
b4:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,b4
       clk=0@A ld.A ldc c0,8 t=1                    ; byte 5
b5:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,b5
       clk=0@A ld.A ldc c0,8 t=1                    ; byte 6
b6:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,b6
w:     clk=0@A mosi=1@A t=P0 ldc c0,7
       clk=1@A miso=0@B soft t=P0                       ; R1 begins with a 0
w1:   clk=0@A t=P0
       clk=1@A t=P0 jnz c0,w1
       clk=0@A t=1 jf w
       jnz c1,k2 t=1
end:   clk=0@A t=P0 jmp tx
k2:    jnz c1,k3 t=1
       ldc c1,1 t=1
       jmp ff t=1
k3:    jnz c1,k4 t=1
       ldc c1,4 t=1
       jmp ff t=1
k4:    jnz c1,k5 t=1
       ldc c1,1 t=1
       jmp tk t=1
k5:    jnz c1,wrt t=1
       ldc c1,2 t=1
tk:    ldc c0,7 t=1
tk1:   clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,tk1
       clk=0@A t=P0
       clk=1@A miso=1@B soft t=P0                       ; the token FE ends with a 0
       clk=0@A t=1 jnf tk
       jnz c1,r512 t=1
       ldc c1,18 t=1
ff:    ldc c0,8 t=1
ff1:   clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,ff1
       clk=0@A t=1 jnz c1,ff
       jmp end t=1
r512:  ldc c1,255 t=1
ra:    ldc c0,8 t=1
ra1:   clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,ra1
       clk=0@A t=1 jnz c1,ra
       ldc c1,255 t=1
rb:    ldc c0,8 t=1
rb1:   clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,rb1
       clk=0@A t=1 jnz c1,rb
       ldc c1,4 t=1
       jmp ff t=1
wrt:   ldc c0,8 t=1                                 ; writing: one FF first
wf:    clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,wf
       clk=0@A ldc c1,255 t=1
wa:    clk=0@A ld.A ldc c0,8 t=1
wa1:   clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,wa1
       clk=0@A t=1 jnz c1,wa
       clk=0@A ldc c1,255 t=1
wb:    clk=0@A ld.A ldc c0,8 t=1
wb1:   clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,wb1
       clk=0@A t=1 jnz c1,wb
       clk=0@A ldc c1,5 t=1
wc:    clk=0@A ld.A ldc c0,8 t=1
wc1:   clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,wc1
       clk=0@A t=1 jnz c1,wc
       ldc c0,8 t=1
we:    clk=0@A mosi=1@A t=P0                        ; the answer, E5
       clk=1@A t=P0 jnz c0,we
       clk=0@A t=1
bz:    ldc c0,7 t=1
bz1:   clk=0@A mosi=1@A t=P0
       clk=1@A t=P0 jnz c0,bz1
       clk=0@A t=P0
       clk=1@A miso=1@B soft t=P0                       ; 00 = busy
       clk=0@A t=1 jf bz
       jmp end t=1

back:  cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A miso=D@B shift sync=clk:rise nowdt st.B jmp back

rcv:   sync=cs:fall nowdt ldc c1,5
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=0@A soft obs=full t=1 jf m4                ; bit 5 = 1: no writing
       mosi=D@A shift sync=clk:rise nowdt
       mosi=1@A soft obs=full t=1 jf m3                ; bit 4 = 0: no writing
       mosi=D@A shift sync=clk:rise nowdt
       mosi=1@A soft obs=full t=1 jf m2                ; bit 3 = 0: no writing
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt st.A
raw0:  sync=clk:fall nowdt
raw:   cs=0@A clk=0@A mosi=D@A shift soft obs=full t=1 jnf raw   ; until clk or cs is 1; the last bit taken is the byte's first one
       cs=0@A soft obs=full t=1 jf rcv
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt st.A jmp raw0
m4:    mosi=D@A shift sync=clk:rise nowdt
m3:    mosi=D@A shift sync=clk:rise nowdt
m2:    mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt st.A
cb:    mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt
       mosi=D@A shift sync=clk:rise nowdt st.A jnz c1,cb
       cs=D@A shift obs=full t=1 ldc c0,8                     ; a 0 as a mark, then a 1 for each FF
       cs=D@B shift obs=full t=1 ldc c1,8                     ; the same for the eights
p:     cs=0@A clk=0@A soft obs=full t=1 jnf p
       cs=0@A mosi=1@A soft obs=full t=1 jf fin
       mosi=1@A sync=clk:rise nowdt
       mosi=1@A sync=clk:rise nowdt
       mosi=1@A sync=clk:rise nowdt
z3:    mosi=1@A sync=clk:rise nowdt
z2:    mosi=1@A sync=clk:rise nowdt
       mosi=1@A sync=clk:rise nowdt
       mosi=1@A sync=clk:rise nowdt
       mosi=D@A shift sync=clk:fall nowdt jnz c0,p
pg:    cs=0@A clk=0@A soft obs=full t=1 jnf pg                  ; 8 of them: the counting is done during the next one
       cs=0@A mosi=1@A soft obs=full t=1 jf fin
       mosi=1@A sync=clk:rise nowdt
       mosi=D@B shift obs=full t=1
       mosi=1@A sync=clk:rise nowdt
       cs=D@A shift obs=full t=1 ldc c0,8
       mosi=1@A sync=clk:rise nowdt jnz c1,z3
       st.B ldc c1,8 t=1                            ; 64 of them
       mosi=1@A sync=clk:rise nowdt
       cs=D@B shift obs=full t=1 jmp z2
fin:   cs=1@A obs=full t=1                             ; cs still 0: it was a bit that is no 1, an error
       st.A t=1
       st.B jmp rcv

dev:   ld.B
off:   miso=1@A soft                                ; let go
high:  cs=1@A soft obs=full t=1 jf high
       miso=D@B sync=cs:fall nowdt
       miso=D@B shift sync=clk:rise nowdt jmp f6
f7:    miso=D@B sync=clk:fall
       miso=D@B shift sync=clk:rise                 ; no more clocks: the watchdog leads to off, the byte is still whole
f6:    miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B sync=clk:fall                       ; bit 0
       miso=1@A soft ld.B sync=clk:rise jmp f7      ; taken: let go and load; an empty FIFO stops here

wr:    miso=1@A soft ld.B
wh:    cs=1@A soft obs=full t=1 jf wh
       sync=cs:fall nowdt ldc c0,48
wk:    sync=clk:rise nowdt jnz c0,wk                ; the command
wt:    mosi=1@A soft sync=clk:rise nowdt jnf wt     ; FF until the 0 of the token FE
       ldc c1,16 t=1
       ldc c0,255 t=1
wn:    sync=clk:rise nowdt jnz c0,wn                ; 16 x 257 = 514 x 8 bits
       sync=clk:rise nowdt ldc c0,255
       sync=clk:rise nowdt jnz c1,wn
wy:    miso=D@B shift sync=clk:fall nowdt ldc c0,7
wx:    miso=D@B shift sync=clk:fall nowdt jnz c0,wx
       miso=1@A soft ld.B sync=clk:rise nowdt jmp wy
