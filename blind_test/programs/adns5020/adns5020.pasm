; ADNS-5020 serial port: SPI mode 3 with one data wire for both directions. Controller at c0 (role A), sensor at s0 (role B).
; Both sides look at the first bit: 1 = write (15 more bits from the controller), 0 = read (7 more, a pause, 8 bits from the sensor).
; Controller, 20 MHz: P0 = half a clock - 1, P1 = 4 us (pause of a read, 5 us with the last clock's high time; ncs high between reads),
;   P2 = 25 us (after a write; also keeps the first edge clear of the start command). h is a spare wire of its own, to look back at the bit.
;   What the sensor answers goes to the host.
; Sensor: only edges count, any clock from about 25 MHz (its bit is out 3 clocks after the fall). It lets go when ncs rises.
; Not handled: ncs going up in the middle of a transaction, the burst read.
.lanes ncs sclk sdio h
.bitorder msb
.errvec s0
c0:    ncs=1@A sclk=1@A sdio=D@B h=1@A t=P2
idle:  ncs=1@A sclk=1@A sdio=D@B h=1@A t=P1 ld.A
       ncs=0@A sdio=D@A t=P0 ldc c0,7
       sclk=0@A sdio=D@A h=D@A t=P0
       sclk=1@A sdio=D@A shift t=P0
       h=1@A rb soft obs=full t=1 jf rd
wa:    sclk=0@A sdio=D@A t=P0
       sclk=1@A sdio=D@A shift t=P0 jnz c0,wa
       ld.A ldc c0,8
wd:    sclk=0@A sdio=D@A t=P0
       sclk=1@A sdio=D@A shift t=P0 jnz c0,wd
       t=P2 frame jmp idle
rd:    sclk=0@A sdio=D@A t=P0
       sclk=1@A sdio=D@A shift t=P0 jnz c0,rd
       sdio=D@B t=P1 ldc c0,8                       ; let go; the pause
rb1:   sclk=0@A sdio=D@B t=P0
       sclk=1@A sdio=D@B shift t=P0 jnz c0,rb1
       st.B frame jmp idle

s0:    sdio=1@A soft                                ; let go
       sync=ncs:fall nowdt ldc c0,7
       sdio=D@A shift sync=sclk:rise nowdt
       sdio=1@A soft obs=full t=1 jf sr             ; first bit 0: read
sa:    sdio=D@A shift sync=sclk:rise nowdt jnz c0,sa
       st.A ldc c0,8
sd:    sdio=D@A shift sync=sclk:rise nowdt jnz c0,sd
       st.A frame jmp s0
sr:    sdio=D@A shift sync=sclk:rise nowdt jnz c0,sr
       st.A
       ld.B ldc c0,8
sb:    sdio=D@B sync=sclk:fall nowdt
       sdio=D@B shift sync=sclk:rise nowdt jnz c0,sb
       sdio=1@A soft sync=ncs:rise nowdt frame jmp s0
