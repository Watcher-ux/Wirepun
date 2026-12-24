; DS2408 on 1-Wire: Match or Skip ROM, then one function with its data. Clock 24 MHz. Made from programs/ds28ea00: master, sn and the device up to the
; ROM code are the same rows, the device's functions are new.
; MASTER (role A), one transaction per start:
;   m0  reset, presence, the ROM part's bytes. Its FIFO empty: it stands still with ha low, and m2 takes over.
;   m2  the function and its data. A read slot is the slot of a 1, so for each byte to be read the host hands over FF (as any 1-Wire master).
;   sn  (role MON) stores every slot after the presence pulse, 8 to a byte: also what the device sent.
;   Master: P0 = 6 us, P1 = 56 us, P2 = 8 us; a slot is one row of each. sn: P0 = 26 us (looks 13 us after the fall), P1 = 470 us.
; DEVICE (role B) at d0, one engine, P0 = 60 us (looks after half of it; a 0 is held that long), P1 = 470 us, P2 = 120 us. It stores all the master
;   sends, tells 55 from CC by bit 0, and the function by its bits 0, 1, 2:  1 1 = C3: sends AA for as long as it is asked;  1 0 = F5: sends its host's
;   bytes;  0 1 = 5A: takes 2 bytes, sends AA itself, then its host's bytes;  0 0 1 = CC: takes bytes;  0 0 0 = F0: takes 2 bytes, then its host's bytes.
; Not handled: one transaction per start for the device too (the master ends F0, F5, CC and C3 by stopping; a later reset isn't seen); the ROM code isn't
; compared (it would answer to any), nor the inverted byte of 5A.
.lanes owr ha
.opendrain owr
.bitorder lsb
.errvec sn
.errvec.A dead
.errvec.B d0
m0:    owr=1@A ha=1@A ldc c0,9
       owr=1@A t=P1                               ; also keeps the first edge clear of the start command
mr:    owr=0@A t=P1 jnz c0,mr                     ; reset: 9 x 56 us
       owr=1@A t=P1
       owr=0@B t=P1 ldc c0,7                      ; presence, looked at 85 us after the reset
mw:    owr=1@A t=P1 jnz c0,mw
mb:    ha=0@A ld.A ldc c0,8
mt:    ha=1@A owr=0@A t=P0
       owr=D@A shift t=P1
       owr=1@A t=P2 jnz c0,mt
       jmp mb

m2:    owr=1@A
mz:    sync=ha:fall by=B nowdt
       ha=0@B soft obs=full by=B t=P0 jf mz       ; only a short low: engine 0 had another byte
       jmp mb

dead:  owr=1@A halt

sn:    sync=owr:fall nowdt
       sync=owr:rise obs=track t=P1               ; ends early if the wire goes back up
       owr=0@A soft obs=full
       jf sn                                      ; not a reset
       sync=owr:rise nowdt
       sync=owr:fall nowdt ldc c0,8               ; presence
sb:    owr=D@B shift sync=owr:fall nowdt t=P0 obs=half jnz c0,sb
       st.B ldc c0,8
       jmp sb

d0:    owr=1@B
dz:    sync=owr:fall nowdt
       sync=owr:rise obs=track t=P1               ; ends early if the wire goes back up
       owr=0@A soft obs=full
       jf dz                                      ; not a reset
       sync=owr:rise nowdt
       t=P0 obs=half                              ; 30 us
       owr=0@B t=P2 obs=full                      ; presence
       owr=1@B ldc c0,7
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       ldc c1,9                                   ; 55 and the ROM code
       owr=0@A soft obs=full t=1 jf dr
       ldc c1,1                                   ; CC
dr:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,dr
       st.A ldc c0,8
       jnz c1,dr
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half   ; the function
       owr=0@A soft obs=full t=1 jf f1                 ; bit 0 = 1
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf f2                 ; bit 1 = 1
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf f4                 ; bit 2 = 1
       ldc c0,5
g0:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,g0
       st.A ldc c1,2                              ; F0
fb:    ldc c0,8
fc:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fc
       st.A jnz c1,fb
da:    ld.B ldc c0,8                              ; the host's bytes; no more: it stands here
db:    owr=D@B shift sync=owr:fall nowdt t=P0 obs=half
       owr=1@B jnz c0,db
       jmp da
f4:    ldc c0,5
g4:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,g4
       st.A ldc c1,255                            ; CC
       jmp fb
f2:    ldc c0,6
g2:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,g2
       st.A ldc c1,2                              ; 5A
fd:    ldc c0,8
fe:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fe
       st.A jnz c1,fd
       ldc c0,4
aa:    owr=0@B sync=owr:fall nowdt t=P0 obs=half  ; AA, bit 0 first; a 0 is held for 30 us
       owr=1@B
       sync=owr:fall nowdt t=P0 obs=half jnz c0,aa
       jmp da
f1:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf f3                 ; bit 1 = 1
       ldc c0,6
g1:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,g1
       st.A jmp da                                ; F5
f3:    ldc c0,6
g3:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,g3
       st.A                                       ; C3
ac:    ldc c0,4
ab:    owr=0@B sync=owr:fall nowdt t=P0 obs=half
       owr=1@B
       sync=owr:fall nowdt t=P0 obs=half jnz c0,ab
       jmp ac
