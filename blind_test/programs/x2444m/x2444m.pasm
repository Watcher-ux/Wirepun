; X2444M / X24C44: one-byte commands, WRITE and READ of a 16-bit word, cs active high. One file, 40 MHz. The talking side after eeprom93xx.pasm.
; CONTROLLER (role A), two engines:
;   tx   0   the instruction, then whole bytes as long as there are any: the word to be written, or 00 for each byte to be read (mosi is 0 there).
;            Takes miso right at each rise of clk (st.B, the byte under the instruction too). FIFO empty = over: it stands still, clk and mosi low.
;   end  11  clk quiet for P1 (4 us): pulls cs low (low wins over tx's 1) until mosi, the first bit of an instruction, is 1 again. tx sees by the
;            low cs that its next byte starts a new instruction.
;   P0 = half a clock - 1; high is P0 + P2 + 2; P1 (tx) = cs up to the first bit - 1.
; MEMORY, two engines:
;   rx   15  (MON) hands over every byte on mosi.
;   dev  23  (B) finds a READ by bits 2 and 1 of the instruction, then sends its host's two bytes: first bit at the fall of clock 8, the others
;            P0 + 1 clocks after each rise. Lets go when cs falls.
.lanes cs clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B dev
tx:    cs=0@A clk=0@A mosi=0@A ld.A ldc c0,8
new:   cs=0@A clk=0@A mosi=0@A t=P0
       cs=0@A mosi=1@A t=P0                        ; every instruction starts with a 1; `end` lets go of cs
       cs=1@A t=P1 jmp bit
bit:   clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A miso=D@B shift t=P2
       clk=1@A t=P0 jnz c0,bit
       clk=0@A mosi=0@A st.B t=1
       ld.A ldc c0,8 t=1                           ; no byte left: it stands here
       cs=1@A rb soft t=P0 jf new                  ; cs is low: a new instruction
       jmp bit t=1

end:   cs=D@B sync=clk:rise by=B nowdt             ; lets go of cs
       sync=clk:rise obs=track by=B t=P1           ; starts again at every clock, ends in silence
       cs=0@A t=1
       sync=mosi:rise by=B nowdt jmp end

rx:    cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt
       cs=1@A mosi=D@A shift sync=clk:rise nowdt st.A jmp rx

dev:   miso=1@A soft t=1                           ; let go
low:   cs=0@A soft obs=full t=1 jf low
       sync=cs:rise nowdt ldc c0,5
d5:    sync=clk:rise nowdt jnz c0,d5
       mosi=1@A soft sync=clk:rise nowdt jf dev    ; bit 2 and bit 1 are 1: READ
       mosi=1@A soft sync=clk:rise nowdt jf dev
       ld.B ldc c0,7 t=1
       sync=clk:rise nowdt
       miso=D@B sync=clk:fall nowdt                ; first bit
a7:    miso=D@B shift sync=clk:rise nowdt obs=full t=P0
       miso=D@B t=1 jnz c0,a7
       ldc c0,7 t=1
       sync=clk:rise nowdt obs=full t=P0 ld.B
       miso=D@B t=1
b7:    miso=D@B shift sync=clk:rise nowdt obs=full t=P0
       miso=D@B t=1 jnz c0,b7
off:   cs=0@A soft obs=full t=1 jf off             ; the last bit stays until cs falls
       jmp dev t=1
