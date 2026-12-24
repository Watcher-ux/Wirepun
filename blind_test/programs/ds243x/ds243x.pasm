; DS2432 on 1-Wire. Master (role A): engine 0 at m0 makes reset, presence and the ROM part, engine 1 at m2 the command and the read slots. A read
; slot is the slot of a 1, so for a byte to be read the host hands over FF, as for any 1-Wire master; engine 2 (role MON, at d0) takes in the
; whole transaction with the device's rows and stores what the device sent. Device (role B) at d0. Slot rows from programs/onewire_link. Clock 24 MHz.
; Master: P0 = 6 us, P1 = 56 us, P2 = 8 us; a slot is one row of each. Engine 0 stops at an empty FIFO with ha low, that starts engine 1.
; Device: P0 = 60 us (sampled at half of it; a 0 is held that long), P1 = 470 us, P2 = 120 us. As MON P0 = 26 us (sampled 13 us after the fall).
;   It tells 55 (8 bytes of ROM code follow) from CC by bit 0, 0F from AA from F0 by bits 0 and 1. After 0F, address and 8 bytes it answers with
;   the CRC-16 it has worked out itself: the engine's CRC16, brought from all ones to 0 by 16 ones (hi is an unused pad, it floats at 1).
;   After F0 and AA it sends what the host has loaded, until that runs out. As MON it checks the CRC-16 after 0F.
; line_code 32 (CRC16) on every engine at d0.
; Not handled: a new reset in the middle of a transaction, or before the host's bytes have all been read; the ROM code isn't compared.
.lanes owr ha hi
.opendrain owr
.bitorder lsb
.errvec.A dead
.errvec d0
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
       owr=1@A soft obs=full t=1 jf dcc           ; CC
       ldc c1,9                                   ; 55 and the ROM code
       jmp dr
dcc:   ldc c1,1
dr:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,dr
       st.A ldc c0,8
       jnz c1,dr
       crcclr ldc c0,16
dq:    hi=D@A shift crc obs=full t=1 jnz c0,dq    ; the CRC register is 0 now
       owr=D@A shift crc sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf dw            ; bit 0: 0F
       owr=D@A shift crc sync=owr:fall nowdt t=P0 obs=half
       ldc c1,1
       owr=0@A soft obs=full t=1 jf dc            ; bit 1: AA, the answer comes at once
       ldc c1,3                                   ; F0 and the address
dc:    ldc c0,6
di:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,di
       st.A ldc c0,8
       jnz c1,di
da:    ld.B ldc c0,8
db:    owr=D@B shift sync=owr:fall nowdt t=P0 obs=half   ; a 0 is held for 30 us
       owr=1@B jnz c0,db
       st.B jmp da
dw:    ldc c1,11
       ldc c0,7
dx:    owr=D@A shift crc sync=owr:fall nowdt t=P0 obs=half jnz c0,dx
       st.A ldc c0,8
       jnz c1,dx
       ldc c0,16
dy:    owr=D@B crcout sync=owr:fall nowdt t=P0 obs=half
       owr=1@B jnz c0,dy
       crcchk by=B frame jmp d0
