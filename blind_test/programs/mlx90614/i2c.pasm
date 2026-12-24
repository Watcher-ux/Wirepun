; I2C, any device, one message per start of the engines. One file for the controller and for the device. Used by nunchuk, hdcp, xfp and mlx90614.
; The program makes START, repeated START, STOP, the clock, ACK and NACK, and finds the end of a write itself. The host passes bytes only.
;
; CONTROLLER (role A). Its engines share pads 0-3 (scl, sda, helpers h and g), each has one part of the message:
;   entry 0  WRITE    START, then its bytes (address first) as long as there are any. Its FIFO is empty = the write is over.
;   entry 3  READ     host bytes: 2 x (count - 1) + (1 = repeated START, 0 = STOP and START), address. Takes over when the writes are over,
;                     or makes the first START when there were none. Count 1 to 128. ACK after each byte but the last. Stores what it reads.
;   entry 2  TAIL     no bytes. Makes the STOP when no other engine takes over after a write.
;   entry 4, 5, 6  2nd WRITE (left out where not needed): goes on with bytes 17 to 32 of the first write (4), or starts a second write
;                     after a repeated START (5) or after STOP and START (6).
; An engine without bytes stands still in its first row and does nothing, so one set-up serves writes, reads and both, of any length.
; A NACK to an address or a written byte ends the message with a STOP.
; How the end of a write is seen: the next byte is loaded while scl is high in the acknowledge clock, with helper h low for 3 clocks. No byte:
; h stays low and the engine stands there, with scl and sda let go. The others see it and take scl in turn: 2nd write, else read, else tail.
; Periods: P0 = hold of sda after scl falls (- 1), P1 = scl high, and the rest of scl low (- 1), P2 = wait between STOP and START (- 1).
;   100 kHz at 40 MHz: P0 24, P1 199: low 5.63 us, high 5.0 us (last clock of a write up to 6.2 us).
;
; DEVICE (role B, entry 1). Acknowledges and stores every byte it is sent, address bytes included; after a read address it sends the bytes that its
; host has put in the FIFO, until the NACK. Never touches scl. Any number of STARTs, repeated STARTs and STOPs. Uses P0 only (sda changes P0 + 1
; clocks after scl falls). It answers every address (one device on the wires), and the host has to have the answer ready in time.
.lanes scl sda h g
.opendrain scl sda
.bitorder msb
.errvec dwait
.errvec.A full            ; the only error a controller can have: the host didn't fetch what was read. It goes on, the byte is lost

      jmp w1 t=1
      jmp dwait t=1
      jmp tail t=1
      jmp rd t=1
      jmp w2c t=1
      jmp w2r t=1
      jmp w2p t=1

; ---- first write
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

; ---- tail
tail: t=P1
      h=1@B soft t=1 jf quiet                  ; no write at all: the read does everything
th:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf th
      jf t1
t1:   jf t2
t2:   jf t3
t3:   jf t4
t4:   jf t5
t5:   scl=1@B soft t=1 jnf stop                ; nobody took scl
tg:   sync=g:fall by=B nowdt obs=edge
      t=1
      g=1@B soft t=1 jnf tg
      jf t6
t6:   jf t7
t7:   jf t8
t8:   scl=1@B soft t=1 jnf stop
      halt

; ---- second write
w2c:  ld.A t=1
c1:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf c1
      jmp vb t=1
w2r:  ld.A t=1
c2:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf c2
      scl=0@A t=P0
      sda=1@A t=P1
      scl=1@A t=P1 jmp vst
w2p:  ld.A t=1
c3:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf c3
      scl=0@A t=P0
      sda=0@A t=P1
      scl=1@A t=P1
      sda=1@A t=P2
vst:  sda=0@A t=P1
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
bend: g=D@B t=1                                ; the bit left in the register: 1 = repeated START
      h=1@B soft t=1 jf first                  ; no write before it
rh:   sync=h:fall by=B nowdt obs=edge
      t=1
      h=1@B soft t=1 jnf rh
      t=1
      t=1
      t=1
      scl=1@B soft t=1 jnf take                ; scl taken: a second write comes first
rg:   sync=g:fall by=B nowdt obs=edge
      t=1
      g=1@B soft t=1 jnf rg
take: scl=0@A t=P0
      sda=D@A t=P1
      scl=1@A t=P1
      sda=1@A rb soft t=1 jnf again            ; sda was low: that was a STOP
      sda=1@A t=P2 jmp again
first: t=P1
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
