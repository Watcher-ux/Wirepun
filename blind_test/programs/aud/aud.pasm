; AUD branch trace of a SuperH controller, clock 10 MHz with the chip at 60 MHz (6 clocks a cell). audata3-0 on pads 0-3, audck 4, naudsync 5, helper h 6.
;
; Sending: four engines in step. e10 makes audata1 and 0, e32 audata3 and 2, sy naudsync, ck the clock. A data line changes every 3 clocks, so an
; engine makes two lines: one right after the clock's fall, the other right after its rise. Every line is steady from 1 clock before the rise to 1 after.
; The host hands over the address bits and, for each branch, two bits that say how many nibbles follow (0 1 2 3 = 1 2 4 8). The program makes the
; commands, the idle nibbles (5 idle clocks between branches), naudsync, the clock and the end. The first branch always has all 32 bits, so its two bits aren't sent.
; Those two bits are needed by all three engines. e10 has them in its data and shows them on audata0 for 3 clocks while the clock is low, where nobody
; reads the line; e32 looks at it there. sy sits on other pads and gets them again, all in one byte: number of branches - 1, then two bits for each.
;  e10: 2 bytes, then for each branch  1 or 2 nibbles: 1 byte (length, bits)   4: length byte, 1 byte   8: length byte, 2 bytes
;  e32: 2 bytes, then for each branch  1 byte (8 nibbles: 2)
; At the end e10 and e32 wait for a byte that doesn't come, with the idle nibble on the lines; the clock goes on.
;
; Listening: the program reads the command, so it knows how many nibbles follow. All four engines run the same rows, one data line each. They start on
; the rise of audata3 (idle is 0011, every command starts with 1) and count clocks from there, at most 9 cells, then wait for the next command.
; An engine sees only four pads, so audck and naudsync are not watched: it works at 10 MHz only.
; Each engine stores one byte a branch, whatever its length; the one on audata1 also stores the command's two low bits. That is more bits
; than the message has (5 bytes for a branch whose command and address are 2 to 5 bytes).
.bitorder msb

.lanes d3 d2 d1 d0
; e10
a:  d1=1@A d0=1@A ld.A
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      d1=1@A d0=1@A
      jmp a8
a8:   d1=D@A shift
      d0=D@A shift
      d1=D@A shift
      d0=D@A shift
      d1=D@A shift
      d0=D@A shift
      d1=D@A shift
      d0=D@A shift ld.A
a4:   d1=D@A shift
      d0=D@A shift
      d1=D@A shift
      d0=D@A shift
a2:   d1=D@A shift
      d0=D@A shift
a1:   d1=D@A shift
      d0=D@A shift jmp ag
ag:  d1=1@A d0=1@A ld.A
      t=1
      d0=D@A shift
      d0=1@A rb soft jnf ah
      t=1
      d0=D@A shift
      d0=1@A rb soft jnf ac2
      t=1
      d1=0@A d0=0@A
      jmp a1
ac2:     t=1
      d1=0@A d0=1@A
      jmp a2
ah:  t=1
      d0=D@A shift
      d0=1@A rb soft jnf ac8
      t=1
      d1=1@A d0=0@A
      ld.A jmp a4
ac8:     t=1
      d1=1@A d0=1@A
      ld.A jmp a8
; e32
b:  d3=0@A d2=0@A ld.A
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      t=1
      d3=1@A d2=0@A
      jmp b8
b8:   d3=D@A shift
      d2=D@A shift
      d3=D@A shift
      d2=D@A shift
      d3=D@A shift
      d2=D@A shift
      d3=D@A shift
      d2=D@A shift ld.A
b4:   d3=D@A shift
      d2=D@A shift
      d3=D@A shift
      d2=D@A shift
b2:   d3=D@A shift
      d2=D@A shift
b1:   d3=D@A shift
      d2=D@A shift jmp bg
bg:  d3=0@A d2=0@A ld.A
      t=1
      t=1
      d0=1@B soft jnf bh
      t=1
      t=1
      d0=1@B soft jnf bc2
      t=1
      d3=1@A d2=0@A
      jmp b1
bc2:     t=1
      d3=1@A d2=0@A
      jmp b2
bh:  t=1
      t=1
      d0=1@B soft jnf bc8
      t=1
      d3=1@A d2=0@A
      jmp b4
bc8:     t=1
      d3=1@A d2=0@A
      jmp b8

; pads 4-6: d3 is audck, d2 naudsync, d1 the helper h
; ck: P0 sets its place in the cell
ck:   d3=0@A t=P0
c1:   d3=1@A
      d3=0@A jmp c1
; sy: c1 = branches still to come
s:    d2=1@A d1=1@A ld.A
      d1=D@A shift
      d1=1@A rb soft jnf s1
      d1=D@A shift
      d1=1@A rb soft jnf s01
      ldc c1,1
      jmp sj
s01:  ldc c1,2
      jmp sj
s1:   d1=D@A shift
      d1=1@A rb soft jnf s11
      ldc c1,3
      jmp sj
s11:  ldc c1,4
      jmp sj
sj:   t=1
      t=1
      ldc c0,15
sn:   d2=0@A
sl:   jnz c0,sl
sg:   d2=1@A jnz c1,sm
      halt
sm:   d1=D@A shift
      d1=1@A rb soft jnf sh
      t=1
      d1=D@A shift
      d1=1@A rb soft jnf sc2
      t=1
      ldc c0,1
      jmp sn
sc2:  t=1
      ldc c0,3
      jmp sn
sh:   t=1
      d1=D@A shift
      d1=1@A rb soft jnf sc8
      t=1
      ldc c0,7
      jmp sn
sc8:  t=1
      ldc c0,15
      jmp sn

; listeners
l0:   d1=1@A soft sync=d3:rise nowdt obs=edge jf l0s
      d0=1@A soft obs=full t=1 jf l04
      d0=D@A shift obs=full t=P0 ldc c0,6
l0r:  d0=D@A shift obs=full t=P1 jnz c0,l0r
l0e:  d0=D@A shift obs=full st.A t=P2 jmp l0
l04:  d0=D@A shift obs=full t=P0 ldc c0,1
      d0=D@A shift obs=full t=P1 jmp l0r
l0s:  d0=1@A soft obs=full t=1 jf l01
      d0=D@A shift obs=full t=P0 jmp l0e
l01:  d0=D@A shift obs=full st.A t=P2 jmp l0
l1:   d1=1@A d0=D@B shift soft sync=d3:rise nowdt obs=edge jf l1s
      d0=1@A d1=D@B shift st.B soft obs=full t=1 jf l14
      d1=D@A shift obs=full t=P0 ldc c0,6
l1r:  d1=D@A shift obs=full t=P1 jnz c0,l1r
l1e:  d1=D@A shift obs=full st.A t=P2 jmp l1
l14:  d1=D@A shift obs=full t=P0 ldc c0,1
      d1=D@A shift obs=full t=P1 jmp l1r
l1s:  d0=1@A d1=D@B shift st.B soft obs=full t=1 jf l11
      d1=D@A shift obs=full t=P0 jmp l1e
l11:  d1=D@A shift obs=full st.A t=P2 jmp l1
l2:   d1=1@A soft sync=d3:rise nowdt obs=edge jf l2s
      d0=1@A soft obs=full t=1 jf l24
      d2=D@A shift obs=full t=P0 ldc c0,6
l2r:  d2=D@A shift obs=full t=P1 jnz c0,l2r
l2e:  d2=D@A shift obs=full st.A t=P2 jmp l2
l24:  d2=D@A shift obs=full t=P0 ldc c0,1
      d2=D@A shift obs=full t=P1 jmp l2r
l2s:  d0=1@A soft obs=full t=1 jf l21
      d2=D@A shift obs=full t=P0 jmp l2e
l21:  d2=D@A shift obs=full st.A t=P2 jmp l2
l3:   d1=1@A soft sync=d3:rise nowdt obs=edge jf l3s
      d0=1@A soft obs=full t=1 jf l34
      d3=D@A shift obs=full t=P0 ldc c0,6
l3r:  d3=D@A shift obs=full t=P1 jnz c0,l3r
l3e:  d3=D@A shift obs=full st.A t=P2 jmp l3
l34:  d3=D@A shift obs=full t=P0 ldc c0,1
      d3=D@A shift obs=full t=P1 jmp l3r
l3s:  d0=1@A soft obs=full t=1 jf l31
      d3=D@A shift obs=full t=P0 jmp l3e
l31:  d3=D@A shift obs=full st.A t=P2 jmp l3
