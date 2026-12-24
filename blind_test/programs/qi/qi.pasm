; Qi, power receiver to charger. Sender at row tx (engine 0, role A) with row tail (engine 1, role B); charger at row rx (role B).
; Clock 1 MHz. The host hands over header, message, checksum. The program makes preamble, start, parity and stop bits and the code.
; Sender: differential bi-phase needs to know the line's level, so the bit rows are there twice: b0 starts with the line at 0, b1 at 1.
; Each bit is also put on the spare wire h; the row after it (rb, soft, one clock) still sees it there and the program branches on it.
; Periods: P0 + 10 = P1 + 1 = P2 + 4 = half a bit, 250 clocks.
; End: when the FIFO is empty in the last half of a stop bit, the row waits with e at 0. tail sees e still low 100 clocks later and
; pulls the line to 0 at the end of the bit (low wins). One packet per start of the engines.
; Charger: one sample per bit, 3/4 of a bit after the change that starts it. The chip's NRZI lane compares it with the sample before:
; same level = 1, other = 0, which is this code. P0/2 = 3/4 bit.
; Is there another byte? The last change of a packet looks like a start bit, so the change after it is waited for in a window (P1, looks at
; both sides of it) and the raw level shows if it came. That look spoils the NRZI memory; a drive row sets it back, on pads that can't
; drive (pin mode 2).
.lanes qi h e
.bitorder lsb
.period P0 240
.period P1 249
.period P2 246
.errvec.A tx
.errvec.B rx
tx:    qi=0@A h=1@A e=1@A ld.A
       ldc c0,8
quiet: qi=0@A t=P1 jnz c0,quiet                   ; 2 ms at 0
       ldc c0,15
pre:   qi=1@A t=P1                                ; preamble: 15 ones
       qi=0@A t=P1 jnz c0,pre
       qi=1@A ldc c0,8 t=P1                       ; start bit
       qi=1@A t=P1 jmp b1
b0:    qi=1@A h=D@A shift t=P0                  ; data bit, line at 0: change, and the bit on h
       h=1@A rb soft                              ; flag = it is a 0
       jf z0
       qi=0@A t=P1 jnz c0,b0                      ; 1: change again
p0:    qi=1@A h=D@A parodd t=P0                 ; parity bit, line at 0
       h=1@A rb soft
       jf pz0
       qi=0@A t=P1
s0:    qi=1@A t=P1                              ; stop bit, line at 0
       qi=0@A e=0@A ld.A                        ; next byte; without one this row holds the line at 0
       e=1@A ldc c0,8 t=P2
       qi=1@A t=P1                              ; start bit
       qi=1@A t=P1 jmp b1
z0:    qi=1@A t=P1 jnz c0,b1
       jmp p1
pz0:   qi=1@A t=P1 jmp s1
b1:    qi=0@A h=D@A shift t=P0                  ; data bit, line at 1: change, and the bit on h
       h=1@A rb soft                              ; flag = it is a 0
       jf z1
       qi=1@A t=P1 jnz c0,b1                      ; 1: change again
p1:    qi=0@A h=D@A parodd t=P0                 ; parity bit, line at 1
       h=1@A rb soft
       jf pz1
       qi=1@A t=P1
s1:    qi=0@A t=P1                              ; stop bit, line at 1
       qi=1@A e=0@A ld.A                        ; next byte; without one this row holds the line at 1
       e=1@A ldc c0,8 t=P2
       qi=0@A t=P1                              ; start bit
       qi=0@A t=P1 jmp b0
z1:    qi=0@A t=P1 jnz c0,b0
       jmp p0
pz1:   qi=0@A t=P1 jmp s0

tail:  e=1@A soft sync=e:fall nowdt obs=half t=P0
       jnf tail
       t=P1 by=B
       qi=0@B by=B halt

rx:    ldc c0,4
skip:  qi=D@A shift sync=qi:any nowdt obs=half t=P0 jnz c0,skip   ; first preamble bits (and the step to 0 at power-up)
       ldc c0,1                                   ; parity flop = 0
hunt:  qi=D@A pareven soft sync=qi:any obs=half t=P0              ; flag = a 1: preamble
       jf hunt
start: qi=1@A soft obs=full                       ; start bit is in; which level?
       jf low
       sync=qi:any obs=track t=P1
       qi=1@A soft obs=full                       ; line was at 1: still there = end of packet
       qi=1@B jf data
       jmp rx
low:   sync=qi:any obs=track t=P1
       qi=0@A soft obs=full
       qi=0@B jf data
       jmp rx
data:  ldc c0,7
       qi=D@A shift obs=half t=P2                 ; first data bit: its change has just been seen
bit:   qi=D@A shift sync=qi:any obs=half t=P0 jnz c0,bit
       qi=D@A parodd sync=qi:any obs=half t=P0    ; parity bit
       ldc c0,1
       qi=D@A parodd sync=qi:any obs=half t=P0    ; stop bit: 1
       st.A frame
       qi=D@A pareven sync=qi:any obs=half t=P0    ; start bit, or the end of the packet
       jmp start
