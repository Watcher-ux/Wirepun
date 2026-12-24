; AVR PDI (XMEGA), clock wire reset, data wire data. Clock 40 MHz.
; Programmer: rows tx (engine 0, role A: enabling, frames, letting go) and clk (engine 1: the clock, runs on for ever). A third engine
;   listens at row dl and keeps every byte on the wire, the instruction and then the device's answer, for the host to read afterwards.
;   After each frame the programmer lets go of data for one idle bit and looks for the next byte; without one it stays off the wire.
; Device: rows rx (role B). It decodes the opcode itself: how many address and data bytes follow, and whether an answer is due; so it is
;   ready for the next instruction after each one. Answer: 17 idle bits after the last stop bit, bytes from the host (if the host is late, the
;   answer is, too). The number of answer bytes comes from the opcode.
; c0 = n + 1 (data or answer bytes), c1 = a + 1 (address bytes): both start at 4 and a 0 among the size bits counts them down.
; Both counters are taken in opcode and address frames, so no ldc can clear the parity there. Instead the parity bit is shifted in as a ninth
; bit, which leaves the parity flop at 0, and "parodd" checks that and the first stop bit (1) in one go. These bytes are stored at their eighth
; bit; a wrong parity or stop bit counts an error and the device goes back to waiting for an opcode.
; It needs about 16 clocks per bit time after a rise: PDI clocks up to about 2 MHz at 40 MHz.
.lanes reset data
.bitorder lsb
.period P0 19
.period P2 199
.errvec.A tx
.errvec.B rx
clk:   reset=1@A t=P2
ck:    reset=0@A t=P0
       reset=1@A t=P0 jmp ck

tx:    data=1@A ldc c0,20
en:    data=1@A sync=reset:fall nowdt by=B jnz c0,en          ; enabling: 20 clocks with data 1
next:  data=1@B soft ld.A ldc c0,8                ; let go; waits here for a byte
       data=0@A sync=reset:fall nowdt by=B                    ; start bit
tb:    data=D@A shift sync=reset:fall nowdt by=B jnz c0,tb
       data=D@A pareven sync=reset:fall nowdt by=B
       data=1@A sync=reset:fall nowdt by=B
       data=1@A sync=reset:fall nowdt by=B
       data=1@B soft sync=reset:fall nowdt by=B jmp next

rx:    ldc c0,4
       ldc c1,4
op:    data=1@A soft sync=reset:rise nowdt jnf op             ; start bit?
       data=D@A shift sync=reset:rise nowdt                   ; n
       data=1@A soft obs=full jnf n1
       jnz c0,n1
n1:    data=D@A shift sync=reset:rise nowdt
       data=1@A soft obs=full jnf a0
       jnz c0,n2
n2:    jnz c0,a0
a0:    data=D@A shift sync=reset:rise nowdt                   ; a
       data=1@A soft obs=full jnf a1
       jnz c1,a1
a1:    data=D@A shift sync=reset:rise nowdt
       data=1@A soft obs=full jnf b4
       jnz c1,a2
a2:    jnz c1,b4
b4:    data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt                   ; bits 5 to 7: which instruction
       data=1@A soft obs=full jnf o1
       data=D@A shift sync=reset:rise nowdt
       data=1@A soft obs=full jnf o01
       data=D@A shift sync=reset:rise nowdt st.A
       data=1@A soft obs=full jnf ldcs
lds:   data=D@A shift sync=reset:rise nowdt                   ; LDS: address, then the answer
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt
la:    data=1@A soft sync=reset:rise nowdt jnf la
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt st.A
       data=D@A shift sync=reset:rise nowdt
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt jnz c1,la
       jmp rp
ldcs:  data=D@A shift sync=reset:rise nowdt                   ; LDCS
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt ldc c0,1
       jmp rp
o01:   data=D@A shift sync=reset:rise nowdt st.A
       data=1@A soft obs=full jnf stcs
sts:   data=D@A shift sync=reset:rise nowdt                   ; STS: address, then data
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt
sa:    data=1@A soft sync=reset:rise nowdt jnf sa
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt
       data=D@A shift sync=reset:rise nowdt st.A
       data=D@A shift sync=reset:rise nowdt
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt jnz c1,sa
dl:    ldc c1,8                                   ; data bytes
dw:    data=1@A soft sync=reset:rise nowdt jnf dw
db:    data=D@A shift sync=reset:rise nowdt jnz c1,db
       data=D@A pareven sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt st.A jnz c0,dl
       frame jmp rx
stcs:  data=D@A shift sync=reset:rise nowdt                   ; STCS
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt ldc c0,1
       jmp dl
o1:    data=D@A shift sync=reset:rise nowdt
       data=1@A soft obs=full jnf o11
       data=D@A shift sync=reset:rise nowdt st.A
       data=1@A soft obs=full jnf st
ld:    data=D@A shift sync=reset:rise nowdt                   ; LD
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt jmp rp
o11:   data=D@A shift sync=reset:rise nowdt st.A
       data=1@A soft obs=full jnf key
st:    data=D@A shift sync=reset:rise nowdt                   ; ST, REPEAT
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt jmp dl
key:   data=D@A shift sync=reset:rise nowdt                   ; KEY
       data=D@A parodd sync=reset:rise nowdt
       data=1@A sync=reset:rise nowdt ldc c0,8
       jmp dl
rp:    ldc c1,17                                  ; guard time
g:     sync=reset:fall nowdt jnz c1,g
rl:    ld.B ldc c1,8
       data=0@B sync=reset:fall nowdt
rb:    data=D@B shift sync=reset:fall nowdt jnz c1,rb
       data=D@B pareven sync=reset:fall nowdt
       data=1@B sync=reset:fall nowdt
       data=1@B sync=reset:fall nowdt jnz c0,rl
       data=1@A soft sync=reset:fall nowdt frame jmp rx       ; let go
