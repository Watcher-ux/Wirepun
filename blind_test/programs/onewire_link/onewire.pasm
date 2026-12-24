; 1-Wire, regular speed. Master at row m0 (role A), device at row d0 (role B). Clock 24 MHz (the slots need no more than 1 MHz).
; The master makes reset, all slots and the eight bytes of read slots by itself; the last bit of the command byte (33: 0, CC: 1) says
; whether it reads 8 bytes or writes 4 more. Both sides look at that bit with a soft compare: the master on the spare wire h.
; Master: P0 = 6 us, P1 = 56 us, P2 = 8 us; a slot is one row of each. Device: P0 = 60 us (sampled at half of it), P1 = 470 us, P2 = 120 us.
; The master wants a presence pulse, else it stops with an error. It stores what it reads (st.B). CRC is the host software's business.
; Not handled: a new reset in the middle of a transaction (the device takes it as a slot).
.lanes owr h
.opendrain owr
.bitorder lsb
.errvec.A dead
.errvec.B d0
m0:    owr=1@A ld.A ldc c0,9
       owr=1@A t=P1                               ; also keeps the first edge clear of the start command
mr:    owr=0@A t=P1 jnz c0,mr                     ; reset: 9 x 56 us
       owr=1@A t=P1
       owr=0@B t=P1 ldc c0,7                      ; presence, looked at 85 us after the reset
mw:    owr=1@A t=P1 jnz c0,mw
       ldc c0,8
mc:    owr=0@A t=P0                               ; command byte
       owr=D@A h=D@A shift t=P1
       owr=1@A t=P2 jnz c0,mc
       h=1@A rb soft ldc c1,4                     ; still sees the last bit: flag = it was 0 = read
       jf mrd
mb:    ld.A ldc c0,8
mt:    owr=0@A t=P0
       owr=D@A shift t=P1
       owr=1@A t=P2 jnz c0,mt
       jnz c1,mb
       frame jmp m0
mrd:   ldc c1,8
mrb:   ldc c0,8
mrt:   owr=0@A t=P0
       owr=D@B shift t=P2                         ; let go; looked at 10 us after the fall
       owr=1@A t=P1 jnz c0,mrt
       st.B jnz c1,mrb
       frame jmp m0
dead:  owr=1@A halt

d0:    sync=owr:fall nowdt
       sync=owr:rise obs=track t=P1               ; ends early if the wire goes back up
       owr=0@A soft obs=full
       jf d0                                      ; not a reset
       sync=owr:rise nowdt
       t=P0 obs=half ldc c0,8                     ; 30 us
       owr=0@B t=P2 obs=full                      ; presence
       owr=1@B
dc:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,dc       ; command, each bit 30 us after the fall
       owr=1@A soft obs=full                      ; flag = last bit was 0 = read
       st.A ldc c1,4
       jf drd
db:    ldc c0,8
dt:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,dt
       st.A jnz c1,db
       frame jmp d0
drd:   ldc c1,8
drb:   ld.B ldc c0,8
drt:   owr=D@B shift sync=owr:fall nowdt t=P0 obs=half   ; a 0 is held for 30 us
       owr=1@B jnz c0,drt
       jnz c1,drb
       frame jmp d0
