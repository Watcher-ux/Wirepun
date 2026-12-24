; SSI32 host (controller): one start, one exchange: a frame of 64 bytes and one of 4. Two engines on the same 4 pads, both role A, 60 MHz.
; The device side is the general SPI program (spi_slow.pasm).
;   row frm: makes cs, clk and the zeros. Counts 64 bytes itself, then the pause, then the second frame: its host byte (ACK) and three times 00.
;   row dat: sends the bytes of frame 1 that aren't fill: CTRL LUN SIZE CRC and the data. When its FIFO is empty it stands still with mosi at 1.
; How frm knows whether dat has a byte: at every byte's start, clk low, dat pulls mosi low for P1 if it has one; frm looks at mosi then. Still 1:
;   frm holds mosi at 0 for these 8 clocks: a 00. So no length is handed over; more data (up to 60) works if the host keeps the FIFO filled.
; P0 = half a clock - 1. frm: P1 = cs before and after the clocks, P2 = 27 (looked at after half of it). dat: P1 = 12.
; For the next exchange the host loads dat first, then the ACK byte (this starts it).
.lanes cs clk mosi miso
.bitorder msb
.errvec frm
frm:   cs=1@A clk=0@A mosi=0@A ld.A ldc c1,64
       cs=1@A t=P1
       cs=0@A t=P0
fb:    clk=0@A mosi=1@A ldc c0,7 t=1
       mosi=1@A rb soft t=P2 jf fc                ; 0 = dat has a byte
       mosi=0@A jnf fe                            ; two rows of 6 clocks: mosi is steady well before clk rises
fe:    jnf fc
fc:    clk=1@A t=P0
       clk=0@A t=P0 jnz c0,fc
       clk=1@A t=P0 jnz c1,fb                     ; the 8th bit; its low time is the look
       clk=0@A t=P1 ldc c0,5
       cs=1@A mosi=0@A t=P1
fp:    cs=1@A t=P1 jnz c0,fp
       cs=0@A mosi=D@A t=P1 ldc c0,8
fa:    clk=1@A mosi=D@A shift t=P0                ; ACK
       clk=0@A mosi=D@A t=P0 jnz c0,fa
       mosi=0@A ldc c0,24 t=1
fz:    clk=1@A t=P0
       clk=0@A t=P0 jnz c0,fz
       cs=0@A t=P1 frame jmp frm

dat:   mosi=1@A ld.A ldc c0,7 t=1
       mosi=0@A t=P1
       mosi=D@A shift t=1
db:    mosi=D@A shift sync=clk:fall by=B nowdt jnz c0,db
       sync=clk:fall by=B nowdt jmp dat
