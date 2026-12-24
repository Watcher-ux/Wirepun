; DS28EA00 on 1-Wire: Match or Skip ROM, then one function with its data. Clock 24 MHz. Master and sn rows from programs/onewire_network, the device
; follows programs/ds243x.
; MASTER (role A), one transaction per start:
;   m0  reset, presence, the ROM part's bytes. Its FIFO empty: it stands still with ha low, and m2 takes over.
;   m2  the function and its data. A read slot is the slot of a 1, so for each byte to be read the host hands over FF (as any 1-Wire master).
;   sn  (role MON) stores every slot after the presence pulse, 8 to a byte: also what the device sent.
;   Master: P0 = 6 us, P1 = 56 us, P2 = 8 us; a slot is one row of each. sn: P0 = 26 us (looks 13 us after the fall), P1 = 470 us.
; DEVICE (role B) at d0, one engine, P0 = 60 us (looks after half of it; a 0 is held that long), P1 = 470 us, P2 = 120 us. It stores all the master
;   sends, tells 55 from CC by bit 0, and the functions by these bits:  bit 0 = 1: F5 (bit 6 = 1), else A5 or 99: 2 bytes, then it answers AA itself;
;   bit 0 = 0, bit 1 = 1: BE (bit 7 = 1), else 4E: 3 bytes;  bits 0, 1 = 0: B4 (bit 7 = 1), else 44 or 48: nothing.
;   BE, B4 and F5 are answered with what the host has loaded: 9 bytes, 1 byte, and as many as there are.
; Not handled: a reset in the middle of a transaction; the ROM code isn't compared (it would answer to any), nor the inverted byte of A5 and 99;
; after F5 the device stands still at the end of its bytes.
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
       ldc c0,6
       owr=0@A soft obs=full t=1 jf f1            ; bit 0 = 1
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf f2            ; bit 1 = 1
fa:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fa
       owr=0@A soft obs=full t=1                  ; bit 7
       st.A ldc c1,1
       jf da                                      ; B4
       frame jmp d0                               ; 44, 48
f2:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,f2
       owr=0@A soft obs=full t=1                  ; bit 7
       st.A ldc c1,9
       jf da                                      ; BE
       ldc c1,3                                   ; 4E
fb:    ldc c0,8
fc:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fc
       st.A jnz c1,fb
       frame jmp d0
f1:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,f1
       owr=0@A soft obs=full t=1                  ; bit 6
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       st.A ldc c1,255
       jf da                                      ; F5
       ldc c1,2                                   ; A5, 99
fd:    ldc c0,8
fe:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fe
       st.A jnz c1,fd
       ldc c0,4
aa:    owr=0@B sync=owr:fall nowdt t=P0 obs=half  ; AA, bit 0 first; a 0 is held for 30 us
       owr=1@B
       sync=owr:fall nowdt t=P0 obs=half jnz c0,aa
       frame jmp d0
da:    ld.B ldc c0,8
db:    owr=D@B shift sync=owr:fall nowdt t=P0 obs=half
       owr=1@B jnz c0,db
       jnz c1,da
       frame jmp d0
