; I2C, long messages: a write of 1 to 48 bytes, STOP, a wait of 13 ms, then a read of 1 to 128 bytes; and the device. Made from i2c.pasm (programs/hdcp).
;
; CONTROLLER (role A), pads 0-3: scl, sda and two helpers h, g between the engines. The host passes bytes only.
;   entry 0  WRITE 1  START, then bytes 1-16 of the write (address first). FIFO empty = it stands still with scl high and h low.
;   entry 2  WRITE 2  bytes 17-32: takes over when h stays low. Its own empty FIFO: stands still with scl high and g low.
;   entry 4  WRITE 3  bytes 33-48: takes over when g stays low.
;   entry 3  READ     host bytes: 2 x (count - 1), address. Takes over when scl has not moved for P2 (52 us), whoever wrote last: makes the STOP,
;                     waits 248 x (P2 + 1), then START and the read, ACK after each byte but the last, STOP. Stores what it reads.
; Engines without bytes stand in their first row and do nothing. A NACK to a written byte ends the message with a STOP.
; Periods at 40 MHz: P0 24 = hold of sda after scl falls - 1, P1 199 = scl high, P2 2099: the wait is 13.02 ms.
; DEVICE (role B, entry 1): as in i2c.pasm. Stores all it is sent, answers a read with its host's bytes until the NACK, never touches scl.
.lanes scl sda h g
.opendrain scl sda
.bitorder msb
.errvec dwait
.errvec.A full            ; the only error a controller can have: the host didn't fetch what was read. It goes on, the byte is lost

      jmp w1 t=1
      jmp dwait t=1
      jmp w2c t=1
      jmp rd t=1
      jmp w3c t=1

; ---- write, bytes 1-16
w1:   h=0@A ld.A t=P0
      h=1@A t=P1
      sda=0@A t=P1                             ; START
wb:   scl=0@A h=1@A t=P0 ldc c0,8
wbit: sda=D@A t=P1
      scl=1@A sda=D@A shift t=P1
      scl=0@A t=P0 jnz c0,wbit
      sda=D@B t=P1                             ; let go for the ACK
      scl=1@A sda=0@B soft t=P1 jf stop
      h=0@A ld.A t=1 jmp wb                    ; no byte left: stands here with scl high

stop: scl=0@A t=P0
      sda=0@A t=P1
      scl=1@A t=P1
      sda=1@A t=P1
quiet: halt

; ---- write, bytes 17-32 and 33-48
w2c:  ld.A t=1
c1:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf c1
      jmp vb t=1
w3c:  ld.A t=1
      t=P2                                     ; the read engine uses g for its count first
c3:   sync=g:fall by=B nowdt obs=edge
      t=1
      g=1@B soft t=1 jnf c3
vb:   scl=0@A g=1@A t=P0 ldc c0,8
vbit: sda=D@A t=P1
      scl=1@A sda=D@A shift t=P1
      scl=0@A t=P0 jnz c0,vbit
      sda=D@B t=P1
      scl=1@A sda=0@B soft t=P1 jf stop
      g=0@A ld.A t=1 jmp vb

; ---- read. First the count into c1: from 128 down by the weight of every 0 bit (g carries the bit for a moment)
rd:   ld.A t=1
      ldc c1,128 t=1
b64:  g=D@A shift t=1
      g=1@A rb soft t=1 jnf b32
      ldc c0,64 t=1
l64:  jnz c1,m64 t=1
m64:  jnz c0,l64 t=1
b32:  g=D@A shift t=1
      g=1@A rb soft t=1 jnf b16
      ldc c0,32 t=1
l32:  jnz c1,m32 t=1
m32:  jnz c0,l32 t=1
b16:  g=D@A shift t=1
      g=1@A rb soft t=1 jnf b8
      ldc c0,16 t=1
l16:  jnz c1,m16 t=1
m16:  jnz c0,l16 t=1
b8:   g=D@A shift t=1
      g=1@A rb soft t=1 jnf b4
      ldc c0,8 t=1
l8:   jnz c1,m8 t=1
m8:   jnz c0,l8 t=1
b4:   g=D@A shift t=1
      g=1@A rb soft t=1 jnf b2
      ldc c0,4 t=1
l4:   jnz c1,m4 t=1
m4:   jnz c0,l4 t=1
b2:   g=D@A shift t=1
      g=1@A rb soft t=1 jnf b1
      jnz c1,m2 t=1
m2:   jnz c1,b1 t=1
b1:   g=D@A shift t=1
      g=1@A rb soft t=1 jnf bend
      jnz c1,bend t=1
bend: g=1@B soft t=1
      sync=scl:fall by=B nowdt obs=edge        ; the write is on its way
      sync=scl:rise by=B nowdt obs=track t=P2  ; every rise starts this row again: it ends when scl stands still
      sda=0@B soft t=1 jf quiet                ; no ACK there: the write was broken off
      scl=0@A t=P0
      sda=0@A t=P1
      scl=1@A t=P1
      sda=1@A t=P1 ldc c0,248                  ; STOP
free: t=P2 jnz c0,free
again: sda=0@A ld.A t=P1                       ; START
      scl=0@A t=P0 ldc c0,8
abit: sda=D@A t=P1
      scl=1@A sda=D@A shift t=P1
      scl=0@A t=P0 jnz c0,abit
      sda=D@B t=P1
      scl=1@A sda=0@B soft t=P1 jf stop
rb:   scl=0@A t=P0 ldc c0,8
rbit: sda=D@B t=P1
      scl=1@A sda=D@B shift t=P1
      scl=0@A t=P0 jnz c0,rbit
      st.B t=1
full: jnz c1,rack t=1
      sda=1@A t=P1                             ; NACK
      scl=1@A t=P1 jmp stop
rack: sda=0@A t=P1                             ; ACK
      scl=1@A t=P1 jmp rb

; ---- device
dwait: scl=1@A soft sync=sda:fall nowdt obs=edge
      jf dwait                                 ; sda fell with scl low: no START
dst:  sync=scl:fall nowdt obs=edge ldc c0,8
da:   sda=D@A shift sync=scl:rise nowdt t=P0 obs=half jnz c0,da
      sda=0@A soft st.A t=P0 obs=full          ; the last bit still stands: 1 = read
      sync=scl:fall nowdt t=P0 obs=full
      sda=0@B jf dr                            ; ACK
dw:   sync=scl:fall nowdt t=P0 obs=full
      sda=D@A ldc c0,7
      sda=D@A shift sync=scl:rise nowdt t=P0 obs=half      ; first bit, or the level before a STOP or repeated START
      sda=0@A soft t=P0 obs=full jf hi
lo:   scl=1@A sda=0@A soft t=P0 obs=full jnf lo
      scl=1@A soft t=P0 obs=full jf bits
      jmp dwait                                ; sda rose: STOP
hi:   scl=1@A sda=1@A soft t=P0 obs=full jnf hi
      scl=1@A soft t=P0 obs=full jf bits
      jmp dst                                  ; sda fell: repeated START
bits: sda=D@A shift sync=scl:rise nowdt t=P0 obs=half jnz c0,bits
      st.A
      sync=scl:fall nowdt t=P0 obs=full
      sda=0@B jmp dw
dr:   sync=scl:fall nowdt t=P0 obs=full ld.B ldc c0,8
dbit: sda=D@B
      sda=D@B shift sync=scl:fall nowdt t=P0 obs=full jnz c0,dbit
      sda=D@A
      sda=0@A soft sync=scl:rise nowdt t=P0 obs=half jf dwait      ; NACK: that was the last byte
      jmp dr
