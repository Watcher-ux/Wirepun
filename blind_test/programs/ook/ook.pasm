; RadioHead / VirtualWire packets (RH_ASK), 2000 bit/s, on-off keying. Role A sends, role B listens. Clock 1 MHz: a bit is 500 clocks.
; The host hands over the packet's bytes, count to checksum. The program makes the preamble, the start symbol, the 4-to-6-bit code
; and the end. The code table is in the rows: a tree over the four bits of a half byte, then six rows of levels; tails are shared.
; Sender: engine 0 sends. It walks the tree at the end of the bit before. It puts each data bit on k, which engine 1 holds low, and
; reads it back: a mismatch means 1. Helper h is low while engine 0 loads a byte: no byte there = end of packet, and engine 1 pulls
; data low when the last bit is over. One packet per start.
; Listener: engine 0. Start: low for 2.5 bits, a rise, then the rest of the start symbol 1 1 1 0 0 1 1 0 1. Every edge sets the bit clock.
; A tree over the six levels finds the half byte, whose four bits are then taken from z (0) and o (1), which engine 1 holds.
; Six levels that are not in the table end the packet and start the search again; the rest level is such a pattern (it starts 0 0 0).
; Made with a small script from the symbol table. Labels: t.. bits sent so far, w.. levels still to send, r.. levels read, n.. bits still to store.
; Periods, engine 0: P0 one bit; sender P1 last bit less the tree, P2 three bits; listener P1 five bits.
.lanes data k h o
.bitorder msb
.errvec hunt
      data=0@A h=1@A ld.A
      ldc c0,18
pre:  data=0@A t=P0
      data=1@A t=P0 jnz c0,pre
      data=0@A t=P2                              ; start symbol
      data=1@A t=P2
      data=0@A t=P0
      t=P0
      data=1@A t=P0
      t=P0
      data=0@A t=P0 ldc c0,3
w1:   data=1@A t=P1 jmp join                     ; last level of a symbol
w0:   data=0@A t=P1
join: jnz c0,same
      h=0@A ld.A
      h=1@A ldc c0,2
t:    k=D@A shift rb soft jf t1
t0:   k=D@A shift rb soft jf t01
t00:  k=D@A shift rb soft jf t001
t000: k=D@A shift rb soft jf t0001
t0000:data=1@A t=P0 jmp w01100 ; 0
t0001:data=0@A t=P0 jmp w11100 ; 1
t001: k=D@A shift rb soft jf t0011
t0010:data=1@A t=P0 jmp w10010 ; 2
t0011:data=1@A t=P0 jmp w01010 ; 3
t01:  k=D@A shift rb soft jf t011
t010: k=D@A shift rb soft jf t0101
t0100:data=0@A t=P0 jmp w11010 ; 4
t0101:data=1@A t=P0 jmp w00110 ; 5
t011: k=D@A shift rb soft jf t0111
t0110:data=0@A t=P0 jmp w10110 ; 6
t0111:data=0@A t=P0 jmp w01110 ; 7
t1:   k=D@A shift rb soft jf t11
t10:  k=D@A shift rb soft jf t101
t100: k=D@A shift rb soft jf t1001
t1000:data=1@A t=P0 jmp w10001 ; 8
t1001:data=1@A t=P0 jmp w01001 ; 9
t101: k=D@A shift rb soft jf t1011
t1010:data=0@A t=P0 jmp w11001 ; A
t1011:data=1@A t=P0 jmp w00101 ; B
t11:  k=D@A shift rb soft jf t111
t110: k=D@A shift rb soft jf t1101
t1100:data=0@A t=P0 jmp w10101 ; C
t1101:data=0@A t=P0 jmp w01101 ; D
t111: k=D@A shift rb soft jf t1111
t1110:data=0@A t=P0 jmp w10011 ; E
t1111:data=0@A t=P0 jmp w01011 ; F
same: t=1
      jmp t
w01100: data=0@A t=P0 jmp w1100
w11100: data=1@A t=P0 jmp w1100
w10010: data=1@A t=P0 jmp w0010
w01010: data=0@A t=P0 jmp w1010
w11010: data=1@A t=P0 jmp w1010
w00110: data=0@A t=P0 jmp w0110
w10110: data=1@A t=P0 jmp w0110
w01110: data=0@A t=P0 jmp w1110
w10001: data=1@A t=P0 jmp w0001
w01001: data=0@A t=P0 jmp w1001
w11001: data=1@A t=P0 jmp w1001
w00101: data=0@A t=P0 jmp w0101
w10101: data=1@A t=P0 jmp w0101
w01101: data=0@A t=P0 jmp w1101
w10011: data=1@A t=P0 jmp w0011
w01011: data=0@A t=P0 jmp w1011
w1100: data=1@A t=P0 jmp w100
w0010: data=0@A t=P0 jmp w010
w1010: data=1@A t=P0 jmp w010
w0110: data=0@A t=P0 jmp w110
w1110: data=1@A t=P0 jmp w110
w0001: data=0@A t=P0 jmp w001
w1001: data=1@A t=P0 jmp w001
w0101: data=0@A t=P0 jmp w101
w1101: data=1@A t=P0 jmp w101
w0011: data=0@A t=P0 jmp w011
w1011: data=1@A t=P0 jmp w011
w100:  data=1@A t=P0 jmp w00
w010:  data=0@A t=P0 jmp w10
w110:  data=1@A t=P0 jmp w10
w001:  data=0@A t=P0 jmp w01
w101:  data=1@A t=P0 jmp w01
w011:  data=0@A t=P0 jmp w11
w00:   data=0@A t=P0 jmp w0
w10:   data=1@A t=P0 jmp w0
w01:   data=0@A t=P0 jmp w1
w11:   data=1@A t=P0 jmp w1

; engine 1 of the sender
tail: k=0@A
watch: h=1@B sync=h:fall by=B nowdt obs=full t=P0 soft jnf watch
      t=P1
      data=0@A frame halt

; engine 1 of the listener
levels: k=0@A o=1@A halt                         ; here k is z

hunt: data=0@A sync=data:any obs=track t=P1 soft jf hunt     ; low for 2.5 bits; the row ends at the next rise
      data=1@A soft obs=full t=1 jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      data=0@A sync=data:any obs=track t=P0 soft jf hunt
      data=0@A sync=data:any obs=track t=P0 soft jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      data=0@A sync=data:any obs=track t=P0 soft jf hunt
      data=1@A sync=data:any obs=track t=P0 soft jf hunt
      ldc c0,2
      jmp r
half: jnz c0,r
      st.A ldc c0,2
r:      data=1@A sync=data:any obs=track t=P0 soft jf r0
r1:     data=1@A sync=data:any obs=track t=P0 soft jf r10
r11:    data=0@A sync=data:any obs=track t=P0 soft jf hunt
r110:   data=0@A sync=data:any obs=track t=P0 soft jf hunt
r1100:  data=1@A sync=data:any obs=track t=P0 soft jf r11000
r11001: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0010
r11000: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1000
r10:    data=1@A sync=data:any obs=track t=P0 soft jf r100
r101:   data=1@A sync=data:any obs=track t=P0 soft jf r1010
r1011:  data=0@A sync=data:any obs=track t=P0 soft jf hunt
r10110: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0000
r1010:  data=1@A sync=data:any obs=track t=P0 soft jf r10100
r10101: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0011
r10100: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1001
r100:   data=1@A sync=data:any obs=track t=P0 soft jf hunt
r1001:  data=1@A sync=data:any obs=track t=P0 soft jf r10010
r10011: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0101
r10010: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1011
r0:     data=1@A sync=data:any obs=track t=P0 soft jf r00
r01:    data=1@A sync=data:any obs=track t=P0 soft jf r010
r011:   data=1@A sync=data:any obs=track t=P0 soft jf r0110
r0111:  data=0@A sync=data:any obs=track t=P0 soft jf hunt
r01110: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0001
r0110:  data=1@A sync=data:any obs=track t=P0 soft jf r01100
r01101: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0100
r01100: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1010
r010:   data=1@A sync=data:any obs=track t=P0 soft jf r0100
r0101:  data=1@A sync=data:any obs=track t=P0 soft jf r01010
r01011: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0110
r01010: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1100
r0100:  data=1@A sync=data:any obs=track t=P0 soft jf hunt
r01001: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1110
r00:    data=1@A sync=data:any obs=track t=P0 soft jf hunt
r001:   data=1@A sync=data:any obs=track t=P0 soft jf r0010
r0011:  data=1@A sync=data:any obs=track t=P0 soft jf r00110
r00111: data=0@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n0111
r00110: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1101
r0010:  data=1@A sync=data:any obs=track t=P0 soft jf hunt
r00101: data=1@A sync=data:any obs=track t=P0 soft jf hunt
        jmp n1111
n0000: k=D@A shift obs=full jmp n000
n0001: k=D@A shift obs=full jmp n001
n0010: k=D@A shift obs=full jmp n010
n0011: k=D@A shift obs=full jmp n011
n0100: k=D@A shift obs=full jmp n100
n0101: k=D@A shift obs=full jmp n101
n0110: k=D@A shift obs=full jmp n110
n0111: k=D@A shift obs=full jmp n111
n1000: o=D@A shift obs=full jmp n000
n1001: o=D@A shift obs=full jmp n001
n1010: o=D@A shift obs=full jmp n010
n1011: o=D@A shift obs=full jmp n011
n1100: o=D@A shift obs=full jmp n100
n1101: o=D@A shift obs=full jmp n101
n1110: o=D@A shift obs=full jmp n110
n1111: o=D@A shift obs=full jmp n111
n000:  k=D@A shift obs=full jmp n00
n001:  k=D@A shift obs=full jmp n01
n010:  k=D@A shift obs=full jmp n10
n011:  k=D@A shift obs=full jmp n11
n100:  o=D@A shift obs=full jmp n00
n101:  o=D@A shift obs=full jmp n01
n110:  o=D@A shift obs=full jmp n10
n111:  o=D@A shift obs=full jmp n11
n00:   k=D@A shift obs=full jmp n0
n01:   k=D@A shift obs=full jmp n1
n10:   o=D@A shift obs=full jmp n0
n11:   o=D@A shift obs=full jmp n1
n0:    k=D@A shift obs=full jmp half
n1:    o=D@A shift obs=full jmp half
