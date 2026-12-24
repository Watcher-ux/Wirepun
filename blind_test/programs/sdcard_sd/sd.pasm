; SD card, SD mode, one command and its response. Host at row tx (role A), card at row rx (role B). Clock 40 MHz.
; P0 = half a clk period of the host. The CRC bytes come from the host software, inside the 6 bytes of the command.
; The host's program finds the response by itself: first 0 within 66 clocks, else none (CMD0). Six ones after the first two bits
; mean R2, 136 bits; its first byte is always 3F and is not stored, so that the other 16 fit into the RX FIFO.
; The card's program answers 5 clocks after the command, not after CMD0, and takes the length from its own response the same way:
; it repeats the index bits on the spare wire h and looks at them there.
; A loop with a check on each bit leaves for a second copy of itself, with the same count, at the first bit that differs.
.lanes clk cmd h
.bitorder msb
.period P0 44
.errvec.A tx
.errvec.B rx
tx:    clk=0@A cmd=D@B ld.A                       ; cmd let go; first byte
       ldc c1,6
tbyte: ldc c0,8
tbit:  clk=0@A cmd=D@A t=P0
       clk=1@A cmd=D@A shift t=P0 jnz c0,tbit
       jnz c1,tmore
       ldc c0,66
twait: clk=0@A cmd=D@B t=P0                       ; let go
       clk=1@A cmd=D@B shift t=P0
       cmd=1@B soft                               ; flag = start bit
       jf tresp
       jnz c0,twait
tend:  ldc c0,10
tidle: clk=0@A cmd=D@B t=P0                       ; clocks after the end
       clk=1@A t=P0 jnz c0,tidle
       clk=0@A frame t=P0 jmp tx
tmore: ld.A jmp tbyte
tresp: clk=0@A cmd=D@B t=P0                       ; transmission bit
       clk=1@A cmd=D@B shift t=P0
       ldc c0,6
tix:   clk=0@A cmd=D@B t=P0                       ; index bits, all 1 so far
       clk=1@A cmd=D@B shift t=P0
       cmd=1@B soft
       jf tnot
       jnz c0,tix
       ldc c1,16                                  ; R2
trb:   ldc c0,8
trbit: clk=0@A cmd=D@B t=P0
       clk=1@A cmd=D@B shift t=P0 jnz c0,trbit
       st.B jnz c1,trb
       jmp tend
tnot:  jnz c0,tix2
       st.B ldc c1,5
       jmp trb
tix2:  clk=0@A cmd=D@B t=P0
       clk=1@A cmd=D@B shift t=P0 jmp tnot

rx:    cmd=D@A shift sync=clk:rise nowdt          ; card: every clock, until a start bit
       cmd=0@A soft obs=full
       jf rx
       cmd=D@A shift sync=clk:rise nowdt
       ldc c0,6
rix:   cmd=D@A shift sync=clk:rise nowdt          ; index bits, all 0 so far
       cmd=0@A soft obs=full
       jf rnot
       jnz c0,rix
       st.A ldc c1,5                              ; CMD0: take the rest, stay silent
r0b:   ldc c0,8
r0:    cmd=D@A shift sync=clk:rise nowdt jnz c0,r0
       st.A jnz c1,r0b
       frame jmp rx
rix2:  cmd=D@A shift sync=clk:rise nowdt
rnot:  jnz c0,rix2
       st.A ldc c1,5
rb:    ldc c0,8
rbit:  cmd=D@A shift sync=clk:rise nowdt jnz c0,rbit
       st.A jnz c1,rb
       frame ldc c0,5
rwait: sync=clk:rise nowdt jnz c0,rwait           ; 5 clocks of 1
       ld.B
       cmd=D@B shift sync=clk:fall nowdt
       cmd=D@B shift sync=clk:fall nowdt
       ldc c0,6
six:   cmd=D@B h=D@B shift sync=clk:fall nowdt    ; own index bits, all 1 so far
       h=1@B rb soft obs=full
       jf snot
       jnz c0,six
       ldc c1,16
sb:    ld.B ldc c0,8
sbit:  cmd=D@B shift sync=clk:fall nowdt jnz c0,sbit
       jnz c1,sb
       cmd=D@A sync=clk:fall nowdt jmp rx         ; let go
six2:  cmd=D@B shift sync=clk:fall nowdt
snot:  jnz c0,six2
       ldc c1,5
       jmp sb
