; Morse code, 20 words a minute, sender. 50 kHz: a unit is 3000 clocks. The host hands over the text in ASCII, the code table is in these rows.
; Engine 0 loads a character and walks down a tree over its bits, high bit first: it puts each bit on k, which engine 1 holds low, and reads it back;
; a mismatch means 1. Where all characters agree there is no question. A leaf sends the first signal; what is left of the code is shared by all
; characters that end alike (o_te = pause, dash, dot). FIFO empty = the line stays off. A character outside the table comes out as a neighbour's code.
; Made with a small script (idea of the ook program of this test). Labels: b... = bits so far, o_... = signals still to send (e dot, t dash).
; P0 = 1 unit, P1 = 3 units, P2 = 3 units less the 45 clocks of the tree.
.lanes data k
.bitorder msb
.period P0 2999
.period P1 8999
.period P2 8954
      data=0@A
next: ld.A
      k=D@A shift
      k=D@A shift rb soft jf b1
      k=D@A shift
      k=D@A shift rb soft jf b011
      k=D@A shift rb soft jf b0101
      k=D@A shift rb soft jf b01001
      k=D@A shift rb soft jf b010001
      k=D@A shift
      t=P0 jmp gap ; space: 4 more units
b010001:k=D@A shift
      data=1@A t=P0 jmp o_teete ; "
b01001:k=D@A shift
      k=D@A shift
      data=1@A t=P0 jmp o_tttte ; '
b0101:k=D@A shift rb soft jf b01011
      k=D@A shift rb soft jf b010101
      k=D@A shift rb soft jf b0101001
      data=1@A t=P1 jmp o_ette ; (
b0101001:data=1@A t=P1 jmp o_ettet ; )
b010101:k=D@A shift
      data=1@A t=P0 jmp o_tete ; +
b01011:k=D@A shift rb soft jf b010111
      k=D@A shift rb soft jf b0101101
      data=1@A t=P1 jmp o_teett ; ,
b0101101:data=1@A t=P1 jmp o_eeeet ; -
b010111:k=D@A shift rb soft jf b0101111
      data=1@A t=P0 jmp o_tetet ; .
b0101111:data=1@A t=P1 jmp o_eete ; /
b011: k=D@A shift rb soft jf b0111
      k=D@A shift rb soft jf b01101
      k=D@A shift rb soft jf b011001
      k=D@A shift rb soft jf b0110001
      data=1@A t=P1 jmp o_tttt ; 0
b0110001:data=1@A t=P0 jmp o_tttt ; 1
b011001:k=D@A shift rb soft jf b0110011
      data=1@A t=P0 jmp o_ettt ; 2
b0110011:data=1@A t=P0 jmp o_eett ; 3
b01101:k=D@A shift rb soft jf b011011
      k=D@A shift rb soft jf b0110101
      data=1@A t=P0 jmp o_eeet ; 4
b0110101:data=1@A t=P0 jmp o_eeee ; 5
b011011:k=D@A shift rb soft jf b0110111
      data=1@A t=P1 jmp o_eeee ; 6
b0110111:data=1@A t=P1 jmp o_teee ; 7
b0111:k=D@A shift rb soft jf b01111
      k=D@A shift rb soft jf b011101
      k=D@A shift rb soft jf b0111001
      data=1@A t=P1 jmp o_ttee ; 8
b0111001:data=1@A t=P1 jmp o_ttte ; 9
b011101:k=D@A shift
      data=1@A t=P1 jmp o_tteee ; :
b01111:k=D@A shift rb soft jf b011111
      k=D@A shift
      data=1@A t=P1 jmp o_eeet ; =
b011111:k=D@A shift
      data=1@A t=P0 jmp o_ettee ; ?
b1:   k=D@A shift
      k=D@A shift rb soft jf b101
      k=D@A shift rb soft jf b1001
      k=D@A shift rb soft jf b10001
      k=D@A shift rb soft jf b100001
      k=D@A shift rb soft jf b1000001
      data=1@A t=P0 jmp o_ttete ; @
b1000001:data=1@A t=P0 jmp o_t ; A
b100001:k=D@A shift rb soft jf b1000011
      data=1@A t=P1 jmp o_eee ; B
b1000011:data=1@A t=P1 jmp o_ete ; C
b10001:k=D@A shift rb soft jf b100011
      k=D@A shift rb soft jf b1000101
      data=1@A t=P1 jmp o_ee ; D
b1000101:data=1@A t=P0 jmp gap ; E
b100011:k=D@A shift rb soft jf b1000111
      data=1@A t=P0 jmp o_ete ; F
b1000111:data=1@A t=P1 jmp o_te ; G
b1001:k=D@A shift rb soft jf b10011
      k=D@A shift rb soft jf b100101
      k=D@A shift rb soft jf b1001001
      data=1@A t=P0 jmp o_eee ; H
b1001001:data=1@A t=P0 jmp o_e ; I
b100101:k=D@A shift rb soft jf b1001011
      data=1@A t=P0 jmp o_ttt ; J
b1001011:data=1@A t=P1 jmp o_et ; K
b10011:k=D@A shift rb soft jf b100111
      k=D@A shift rb soft jf b1001101
      data=1@A t=P0 jmp o_tee ; L
b1001101:data=1@A t=P1 jmp o_t ; M
b100111:k=D@A shift rb soft jf b1001111
      data=1@A t=P1 jmp o_e ; N
b1001111:data=1@A t=P1 jmp o_tt ; O
b101: k=D@A shift rb soft jf b1011
      k=D@A shift rb soft jf b10101
      k=D@A shift rb soft jf b101001
      k=D@A shift rb soft jf b1010001
      data=1@A t=P0 jmp o_tte ; P
b1010001:data=1@A t=P1 jmp o_tet ; Q
b101001:k=D@A shift rb soft jf b1010011
      data=1@A t=P0 jmp o_te ; R
b1010011:data=1@A t=P0 jmp o_ee ; S
b10101:k=D@A shift rb soft jf b101011
      k=D@A shift rb soft jf b1010101
      data=1@A t=P1 jmp gap ; T
b1010101:data=1@A t=P0 jmp o_et ; U
b101011:k=D@A shift rb soft jf b1010111
      data=1@A t=P0 jmp o_eet ; V
b1010111:data=1@A t=P0 jmp o_tt ; W
b1011:k=D@A shift
      k=D@A shift rb soft jf b101101
      k=D@A shift rb soft jf b1011001
      data=1@A t=P1 jmp o_eet ; X
b1011001:data=1@A t=P1 jmp o_ett ; Y
b101101:k=D@A shift
      data=1@A t=P1 jmp o_tee ; Z
o_tttte: data=0@A t=P0
      data=1@A t=P1 jmp o_ttte
o_ttete: data=0@A t=P0
      data=1@A t=P1 jmp o_tete
o_tteee: data=0@A t=P0
      data=1@A t=P1 jmp o_teee
o_tetet: data=0@A t=P0
      data=1@A t=P1 jmp o_etet
o_teett: data=0@A t=P0
      data=1@A t=P1 jmp o_eett
o_teete: data=0@A t=P0
      data=1@A t=P1 jmp o_eete
o_ettet: data=0@A t=P0
      data=1@A t=P0 jmp o_ttet
o_ettee: data=0@A t=P0
      data=1@A t=P0 jmp o_ttee
o_eeeet: data=0@A t=P0
      data=1@A t=P0 jmp o_eeet
o_tttt: data=0@A t=P0
      data=1@A t=P1 jmp o_ttt
o_ttte: data=0@A t=P0
      data=1@A t=P1 jmp o_tte
o_ttet: data=0@A t=P0
      data=1@A t=P1 jmp o_tet
o_ttee: data=0@A t=P0
      data=1@A t=P1 jmp o_tee
o_tete: data=0@A t=P0
      data=1@A t=P1 jmp o_ete
o_teee: data=0@A t=P0
      data=1@A t=P1 jmp o_eee
o_ettt: data=0@A t=P0
      data=1@A t=P0 jmp o_ttt
o_ette: data=0@A t=P0
      data=1@A t=P0 jmp o_tte
o_etet: data=0@A t=P0
      data=1@A t=P0 jmp o_tet
o_eett: data=0@A t=P0
      data=1@A t=P0 jmp o_ett
o_eete: data=0@A t=P0
      data=1@A t=P0 jmp o_ete
o_eeet: data=0@A t=P0
      data=1@A t=P0 jmp o_eet
o_eeee: data=0@A t=P0
      data=1@A t=P0 jmp o_eee
o_ttt: data=0@A t=P0
      data=1@A t=P1 jmp o_tt
o_tte: data=0@A t=P0
      data=1@A t=P1 jmp o_te
o_tet: data=0@A t=P0
      data=1@A t=P1 jmp o_et
o_tee: data=0@A t=P0
      data=1@A t=P1 jmp o_ee
o_ett: data=0@A t=P0
      data=1@A t=P0 jmp o_tt
o_ete: data=0@A t=P0
      data=1@A t=P0 jmp o_te
o_eet: data=0@A t=P0
      data=1@A t=P0 jmp o_et
o_eee: data=0@A t=P0
      data=1@A t=P0 jmp o_ee
o_tt: data=0@A t=P0
      data=1@A t=P1 jmp o_t
o_te: data=0@A t=P0
      data=1@A t=P1 jmp o_e
o_et: data=0@A t=P0
      data=1@A t=P0 jmp o_t
o_ee: data=0@A t=P0
      data=1@A t=P0 jmp o_e
o_t: data=0@A t=P0
      data=1@A t=P1 jmp gap
o_e: data=0@A t=P0
      data=1@A t=P0 jmp gap
gap:  data=0@A t=P2 jmp next

; engine 1
low:  k=0@A halt
