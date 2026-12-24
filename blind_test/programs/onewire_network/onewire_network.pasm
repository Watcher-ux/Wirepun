; 1-Wire network layer: Read, Match, Skip and Search ROM, then a function with its data. Clock 24 MHz. Rows from programs/ds243x and onewire_link.
; MASTER (role A), three engines, one transaction per start:
;   m0  reset, presence, the ROM part's bytes. Its FIFO empty: it stands still with ha low, and the next engine that has bytes takes over.
;   m2  the function and its data. A read slot is the slot of a 1, so for each byte to be read the host hands over FF (as any 1-Wire master).
;   ms  Search ROM: gets only the F0. It reads each bit and its opposite from the wire and writes the bit back itself, 64 times: the host needs
;       no ROM code. Bit and opposite both 1 = no device: it stops with an error. Both 0 (several devices differ): it goes on with the 0.
;   sn  (role MON) stores every slot after the presence pulse, 8 to a byte: what the devices sent, and in a search bit, opposite, direction.
;   Master: P0 = 6 us, P1 = 56 us, P2 = 8 us; a slot is one row of each. sn: P0 = 26 us (looks 13 us after the fall), P1 = 470 us.
; DEVICE (role B), two engines, P0 = 60 us (looks after half of it; a 0 is held that long), P1 = 470 us, P2 = 120 us:
;   d0  reset, presence, ROM command. Its host gives it the 8 bytes of its own ROM code, sent after 33 and F0. In a search it is silent from the
;       first direction bit that isn't its own on. After 55 and CC it pulls ha low for the other engine.
;   fn  the function: 44, 4E and 3 bytes, or BE and the 9 bytes from its host.
; Not handled: a reset in the middle of a transaction; after 55 the ROM code isn't compared (every device would answer); alarm search.
.lanes owr ha hi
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

ms:    owr=1@A
my:    sync=ha:fall by=B nowdt
       ha=0@B soft obs=full by=B t=P0 jf my
       owr=1@A ld.A ldc c0,8
mu:    owr=0@A t=P0
       owr=D@A shift t=P1
       owr=1@A t=P2 jnz c0,mu
       ldc c0,64
mv:    owr=0@A t=P0                               ; the bit
       owr=1@B soft t=P2                          ; let go; looked at 10 us after the fall
       owr=1@A t=P1 jf mv0
       owr=0@A t=P0                               ; 1: its opposite has to be 0
       owr=0@B t=P2
       owr=1@A t=P1
       owr=0@A t=P0                               ; write 1
       owr=1@A t=P1 jmp mvn
mv0:   owr=0@A t=P0                               ; 0: its opposite, 0 or 1
       owr=1@A t=P1
       owr=1@A t=P2
       owr=0@A t=P0                               ; write 0
       owr=0@A t=P1
mvn:   owr=1@A t=P2 jnz c0,mv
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

d0:    owr=1@B ha=1@B
dz:    sync=owr:fall nowdt
       sync=owr:rise obs=track t=P1
       owr=0@A soft obs=full
       jf dz                                      ; not a reset
       sync=owr:rise nowdt
       t=P0 obs=half                              ; 30 us
       owr=0@B t=P2 obs=full                      ; presence
       owr=1@B
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=1@A soft obs=full t=1 jf dlo           ; bit 0
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       ldc c0,6
       ldc c1,9
       owr=1@A soft obs=full t=1 jf dn            ; bit 1 = 0: 55, 8 more bytes come
di:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,di
       st.A ldc c1,8                              ; 33
drb:   ld.B ldc c0,8
drt:   owr=D@B shift sync=owr:fall nowdt t=P0 obs=half   ; a 0 is held for 30 us
       owr=1@B jnz c0,drt
       jnz c1,drb
       frame jmp d0
dlo:   owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       ldc c1,1
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       ldc c0,5
       owr=1@A soft obs=full t=1 jf ds            ; bit 2 = 0: F0, else CC
dn:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,dn
       st.A ldc c0,8
       jnz c1,dn
       ha=0@B frame                               ; the function engine's turn
       jmp d0
ds:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,ds
       st.A ldc c1,8
db:    ld.B ldc c0,8
dq:    owr=D@B hi=D@B shift sync=owr:fall nowdt t=P0 obs=half   ; own bit; hi keeps it
       owr=1@B
       hi=1@B rb soft by=B t=1 jf dq0             ; still sees the bit
       owr=0@B sync=owr:fall nowdt t=P0 obs=half  ; 1: the opposite is 0
       owr=1@B
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=1@A soft obs=full t=1 jf d0            ; the master went the other way: silent until the next reset
       jmp dnx
dq0:   owr=1@B sync=owr:fall nowdt t=P0 obs=half
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=0@A soft obs=full t=1 jf d0
dnx:   jnz c0,dq
       st.A
       jnz c1,db
       frame jmp d0

fn:    sync=ha:fall nowdt
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       owr=D@A shift sync=owr:fall nowdt t=P0 obs=half
       ldc c0,6
       owr=1@A soft obs=full t=1 jf f44           ; bit 1 = 0: 44
fb:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fb
       owr=1@A soft obs=full t=1                  ; bit 7 = 0: 4E
       st.A ldc c1,3
       jf fw
       ldc c1,9                                   ; BE
fr:    ld.B ldc c0,8
ft:    owr=D@B shift sync=owr:fall nowdt t=P0 obs=half
       owr=1@B jnz c0,ft
       jnz c1,fr
       jmp fn
fw:    ldc c0,8
fx:    owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,fx
       st.A
       jnz c1,fw
       jmp fn
f44:   owr=D@A shift sync=owr:fall nowdt t=P0 obs=half jnz c0,f44
       st.A jmp fn
