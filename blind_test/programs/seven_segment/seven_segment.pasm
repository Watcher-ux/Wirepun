; One-digit 7-segment display, segments a to g. Lanes p q r s are a b e g for engines 0 and 2 (pads 0-3) and c d f for engines 1 and 3
; (pads 4-6). The program holds the font, the times and the end; the host hands over the characters. Clock 20 kHz, one clock = 50 us;
; both halves of a digit run in step, so all seven segments change on the same clock.
;
; Showing. An engine sees four pads, so each half of the digit needs the character: it goes to both halves as a half byte, 8 bits a
; character in all. Engines 0 and 1 (main) walk a tree over the four bits and end at the row that lights their segments.
; To branch, a bit is put on p while engines 2 and 3 (hold) keep p dark, and read back: a mismatch means 1.
; The first byte says whether the number of characters is odd: 8x = odd, x is the first character; 00 = even, the characters follow in
; pairs. No more bytes = the end, everything stays dark.
; Periods. main: P0 lit, P1 dark. hold: P0 lit, P1 dark, P2 the 24 clocks of the tree.
;
; Reading. Engine 0 watches a b e g, engine 1 c d f; neither half alone tells the character. But the table has a lucky property: each half
; can give a number, 4 bits from a b e g and 3 bits (8, 2, 1) from c d f, so that their XOR is the character. That is what the program makes,
; and the host only XORs the two. The number's bits are taken from segments that the program knows to be on or off by then.
; Polarity bits are set for a b e and c d f, so p q r read 1 = dark: that way every character has a lane at 1 and one at 0 where needed.
; Engine 0 stores two characters a byte (a single one at the end too), engine 1 packs 3 bits after 3 bits and always stores a last,
; partly filled byte at the end. 4 to 8 characters give 4 to 8 bytes in all, and the two counts tell how many characters there were.
; The end: dark for 325 ms. Periods: P0 1/4 s from the first light to the reading, P1 1 ms.
.lanes p q r s
.bitorder msb

; segments a b e g
s0:  p=0@A q=0@A r=0@A s=0@A ld.A
      t=1
      t=1
      p=D@A shift rb soft jf m0x
      t=1
      t=1
      t=1
m0:  p=0@A q=0@A r=0@A s=0@A ld.A
      ldc c0,2
m0d: p=0@A q=0@A r=0@A s=0@A t=P1
m0t: p=D@A shift rb soft jf m01
m00: p=D@A shift rb soft jf m001
m000: p=D@A shift rb soft jf m0001
m0000: p=D@A shift rb soft jf m00001
m00000: p=1@A q=1@A r=1@A s=0@A t=P0 jmp m0o ; 0
m00001: p=0@A q=1@A r=0@A s=0@A t=P0 jmp m0o ; 1
m0001: p=D@A shift rb soft jf m00011
m00010: p=1@A q=1@A r=1@A s=1@A t=P0 jmp m0o ; 2
m00011: p=1@A q=1@A r=0@A s=1@A t=P0 jmp m0o ; 3
m001: p=D@A shift rb soft jf m0011
m0010: p=D@A shift rb soft jf m00101
m00100: p=0@A q=1@A r=0@A s=1@A t=P0 jmp m0o ; 4
m00101: p=1@A q=0@A r=0@A s=1@A t=P0 jmp m0o ; 5
m0011: p=D@A shift rb soft jf m00111
m00110: p=1@A q=0@A r=1@A s=1@A t=P0 jmp m0o ; 6
m00111: p=1@A q=1@A r=0@A s=0@A t=P0 jmp m0o ; 7
m01: p=D@A shift rb soft jf m011
m010: p=D@A shift rb soft jf m0101
m0100: p=D@A shift rb soft jf m01001
m01000: p=1@A q=1@A r=1@A s=1@A t=P0 jmp m0o ; 8
m01001: p=1@A q=1@A r=0@A s=1@A t=P0 jmp m0o ; 9
m0101: p=D@A shift rb soft jf m01011
m01010: p=1@A q=1@A r=1@A s=1@A t=P0 jmp m0o ; A
m01011: p=0@A q=0@A r=1@A s=1@A t=P0 jmp m0o ; B
m011: p=D@A shift rb soft jf m0111
m0110: p=D@A shift rb soft jf m01101
m01100: p=1@A q=0@A r=1@A s=0@A t=P0 jmp m0o ; C
m01101: p=0@A q=1@A r=1@A s=1@A t=P0 jmp m0o ; D
m0111: p=D@A shift rb soft jf m01111
m01110: p=1@A q=0@A r=1@A s=1@A t=P0 jmp m0o ; E
m01111: p=1@A q=0@A r=1@A s=1@A t=P0 jmp m0o ; F
m0o: p=0@A q=0@A r=0@A s=0@A jnz c0,m0s
      jmp m0
m0s: t=1
      t=1
      jmp m0d
m0x: p=D@A shift
      p=D@A shift
      p=D@A shift
      ldc c0,1
      jmp m0d
; hold
h0:  p=0@A q=0@A r=0@A s=0@A
      t=1
      t=1
      t=1 jf h0o
h0o: p=0@A q=0@A r=0@A s=0@A
      t=1
      t=1
      t=1
      t=1
      t=P1
      t=P2
      p=0@B q=0@B r=0@B s=0@B soft t=P0 jmp h0o

; segments c d f
s1:  p=0@A q=0@A r=0@A ld.A
      t=1
      t=1
      p=D@A shift rb soft jf m1x
      t=1
      t=1
      t=1
m1:  p=0@A q=0@A r=0@A ld.A
      ldc c0,2
m1d: p=0@A q=0@A r=0@A t=P1
m1t: p=D@A shift rb soft jf m11
m10: p=D@A shift rb soft jf m101
m100: p=D@A shift rb soft jf m1001
m1000: p=D@A shift rb soft jf m10001
m10000: p=1@A q=1@A r=1@A t=P0 jmp m1o ; 0
m10001: p=1@A q=0@A r=0@A t=P0 jmp m1o ; 1
m1001: p=D@A shift rb soft jf m10011
m10010: p=0@A q=1@A r=0@A t=P0 jmp m1o ; 2
m10011: p=1@A q=1@A r=0@A t=P0 jmp m1o ; 3
m101: p=D@A shift rb soft jf m1011
m1010: p=D@A shift rb soft jf m10101
m10100: p=1@A q=0@A r=1@A t=P0 jmp m1o ; 4
m10101: p=1@A q=1@A r=1@A t=P0 jmp m1o ; 5
m1011: p=D@A shift rb soft jf m10111
m10110: p=1@A q=1@A r=1@A t=P0 jmp m1o ; 6
m10111: p=1@A q=0@A r=0@A t=P0 jmp m1o ; 7
m11: p=D@A shift rb soft jf m111
m110: p=D@A shift rb soft jf m1101
m1100: p=D@A shift rb soft jf m11001
m11000: p=1@A q=1@A r=1@A t=P0 jmp m1o ; 8
m11001: p=1@A q=1@A r=1@A t=P0 jmp m1o ; 9
m1101: p=D@A shift rb soft jf m11011
m11010: p=1@A q=0@A r=1@A t=P0 jmp m1o ; A
m11011: p=1@A q=1@A r=1@A t=P0 jmp m1o ; B
m111: p=D@A shift rb soft jf m1111
m1110: p=D@A shift rb soft jf m11101
m11100: p=0@A q=1@A r=1@A t=P0 jmp m1o ; C
m11101: p=1@A q=1@A r=0@A t=P0 jmp m1o ; D
m1111: p=D@A shift rb soft jf m11111
m11110: p=0@A q=1@A r=1@A t=P0 jmp m1o ; E
m11111: p=0@A q=0@A r=1@A t=P0 jmp m1o ; F
m1o: p=0@A q=0@A r=0@A jnz c0,m1s
      jmp m1
m1s: t=1
      t=1
      jmp m1d
m1x: p=D@A shift
      p=D@A shift
      p=D@A shift
      ldc c0,1
      jmp m1d
; hold
h1:  p=0@A q=0@A r=0@A
      t=1
      t=1
      t=1 jf h1o
h1o: p=0@A q=0@A r=0@A
      t=1
      t=1
      t=1
      t=1
      t=P1
      t=P2
      p=0@B q=0@B r=0@B soft t=P0 jmp h1o

; reading a b e g
r0:  ldc c0,2
r0i: p=1@A q=1@A r=1@A s=0@A soft obs=full t=P1 jnf r0i
r0l: t=P0 obs=full
 p=1@A soft obs=full jf r0n2
r0n1: q=0@A soft obs=full jf r0cprpp
r0n3: r=1@A soft obs=full jf r0cqppp
r0n4: s=1@A soft obs=full jf r0cqqqq
      jmp r0cqppq
r0n2: q=1@A soft obs=full jf r0n6
r0n5: r=0@A soft obs=full jf r0cpqpq
r0n7: s=1@A soft obs=full jf r0cpqpp
      jmp r0cpqqp
r0n6: r=1@A soft obs=full jf r0n9
r0n8: s=1@A soft obs=full jf r0cprrp
      jmp r0crppr
r0n9: s=1@A soft obs=full jf r0cpppp
      jmp r0csppp
r0cprpp: p=D@A shift obs=full jmp r0crpp
r0cqppp: q=D@A shift obs=full jmp r0cppp
r0cqppq: q=D@A shift obs=full jmp r0cppq
r0cqqqq: q=D@A shift obs=full jmp r0cqqq
r0cpqpq: p=D@A shift obs=full jmp r0cqpq
r0cpqqp: p=D@A shift obs=full jmp r0cqqp
r0cpqpp: p=D@A shift obs=full jmp r0cqpp
r0crppr: r=D@A shift obs=full jmp r0cppr
r0cprrp: p=D@A shift obs=full jmp r0crrp
r0csppp: s=D@A shift obs=full jmp r0cppp
r0cpppp: p=D@A shift obs=full jmp r0cppp
r0crpp: r=D@A shift obs=full jmp r0cpp
r0cppp: p=D@A shift obs=full jmp r0cpp
r0cppq: p=D@A shift obs=full jmp r0cpq
r0cqqq: q=D@A shift obs=full jmp r0cqq
r0cqpq: q=D@A shift obs=full jmp r0cpq
r0cqqp: q=D@A shift obs=full jmp r0cqp
r0cqpp: q=D@A shift obs=full jmp r0cpp
r0cppr: p=D@A shift obs=full jmp r0cpr
r0crrp: r=D@A shift obs=full jmp r0crp
r0cpp: p=D@A shift obs=full jmp r0cp
r0cpq: p=D@A shift obs=full jmp r0cq
r0cqq: q=D@A shift obs=full jmp r0cq
r0cqp: q=D@A shift obs=full jmp r0cp
r0cpr: p=D@A shift obs=full jmp r0cr
r0crp: r=D@A shift obs=full jmp r0cp
r0cp: p=D@A shift obs=full jmp r0j
r0cq: q=D@A shift obs=full jmp r0j
r0cr: r=D@A shift obs=full jmp r0j
r0j: jnz c0,r0g
      st.A ldc c0,2
r0g: p=1@A q=1@A r=1@A s=0@A soft obs=full t=P1 jf r0g
      ldc c1,250
r0w: p=1@A q=1@A r=1@A s=0@A soft obs=full t=P1 jf r0l
      jnz c1,r0w
      jnz c0,r0
      st.A frame jmp r0

; reading c d f
r1:  ldc c0,8
r1i: p=1@A q=1@A r=1@A soft obs=full t=P1 jnf r1i
r1l: t=P0 obs=full
 p=1@A soft obs=full jf r1n2
r1n1: q=0@A soft obs=full jf r1cprp
r1n3: r=1@A soft obs=full jf r1cpqq
      jmp r1cppq
r1n2: q=1@A soft obs=full jf r1n5
r1n4: r=1@A soft obs=full jf r1cpqp
      jmp r1cppq
r1n5: r=1@A soft obs=full jf r1cppp
      jmp r1crrp
r1cprp: p=D@A shift obs=full jnz c0,r1crp
      st.A ldc c0,8
      jmp r1crp
r1cppq: p=D@A shift obs=full jnz c0,r1cpq
      st.A ldc c0,8
      jmp r1cpq
r1cpqq: p=D@A shift obs=full jnz c0,r1cqq
      st.A ldc c0,8
      jmp r1cqq
r1cpqp: p=D@A shift obs=full jnz c0,r1cqp
      st.A ldc c0,8
      jmp r1cqp
r1crrp: r=D@A shift obs=full jnz c0,r1crp
      st.A ldc c0,8
      jmp r1crp
r1cppp: p=D@A shift obs=full jnz c0,r1cpp
      st.A ldc c0,8
      jmp r1cpp
r1crp: r=D@A shift obs=full jnz c0,r1cp
      st.A ldc c0,8
      jmp r1cp
r1cpq: p=D@A shift obs=full jnz c0,r1cq
      st.A ldc c0,8
      jmp r1cq
r1cqq: q=D@A shift obs=full jnz c0,r1cq
      st.A ldc c0,8
      jmp r1cq
r1cqp: q=D@A shift obs=full jnz c0,r1cp
      st.A ldc c0,8
      jmp r1cp
r1cpp: p=D@A shift obs=full jnz c0,r1cp
      st.A ldc c0,8
      jmp r1cp
r1cp: p=D@A shift obs=full jnz c0,r1j
      st.A ldc c0,8
      jmp r1j
r1cq: q=D@A shift obs=full jnz c0,r1j
      st.A ldc c0,8
      jmp r1j
r1j: p=1@A q=1@A r=1@A soft obs=full t=P1 jf r1j
      ldc c1,250
r1w: p=1@A q=1@A r=1@A soft obs=full t=P1 jf r1l
      jnz c1,r1w
      st.A frame jmp r1

