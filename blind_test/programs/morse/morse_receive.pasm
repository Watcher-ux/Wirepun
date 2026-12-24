; Morse code, 20 words a minute, receiver. 50 kHz: a unit is 3000 clocks. The code table is in these rows, the host gets ASCII.
; Engine 1 (role A, row `watch`) times the line and pulses k for every event, with s and c telling which:
;   s c = 1 0 dot, 1 1 dash, 0 1 end of a character (1.6 units off) or, straight after another end, a space (it comes when the next word begins).
; Engine 0 (role B) walks down a tree of dots and dashes, two rows a place: is it the end? dot or dash? At an end it stores the character,
; low bit first, taking 0s from s and 1s from c. Characters whose remaining bits are the same share the rows (v...). A code that isn't in the
; table is left out. Made with a small script from the table. Labels: n_te = dash, dot so far (e dot, t dash).
; P0 = 1.6 units, P1 = 0.8 units: a row of P that watches for an edge ends at the edge if it comes after P/2, else at P.
.lanes data k s c
.bitorder lsb
.period P0 4800
.period P1 2400
.errvec.B bad
root:    s=0@A soft sync=k:rise nowdt jnf e_sp
         c=1@A soft obs=full jnf n_t
n_e:     s=0@A soft sync=k:rise nowdt jnf e_e
         c=1@A soft obs=full jnf n_et
n_ee:    s=0@A soft sync=k:rise nowdt jnf e_ee
         c=1@A soft obs=full jnf n_eet
n_eee:   s=0@A soft sync=k:rise nowdt jnf e_eee
         c=1@A soft obs=full jnf n_eeet
n_eeee:  s=0@A soft sync=k:rise nowdt jnf e_eeee
         c=1@A soft obs=full jnf n_eeeet
n_eeeee: c=D@A s=0@A shift sync=k:rise nowdt jmp v010110 ; 5
n_eeeet: s=D@A c=1@A shift sync=k:rise nowdt jmp v010110 ; 4
n_eeet:  s=0@A soft sync=k:rise nowdt jnf e_eeet
         c=1@A soft obs=full jf bad
n_eeett: c=D@A s=0@A shift sync=k:rise nowdt jmp v100110 ; 3
n_eet:   s=0@A soft sync=k:rise nowdt jnf e_eet
         c=1@A soft obs=full jnf n_eett
n_eete:  s=D@A c=1@A shift sync=k:rise nowdt jmp v110001 ; F
n_eett:  s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf n_eettt
n_eette: s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf bad
n_eettee: c=D@A s=0@A shift sync=k:rise nowdt jmp v111110 ; ?
n_eettt: s=D@A c=1@A shift sync=k:rise nowdt jmp v100110 ; 2
n_et:    s=0@A soft sync=k:rise nowdt jnf e_et
         c=1@A soft obs=full jnf n_ett
n_ete:   s=0@A soft sync=k:rise nowdt jnf e_ete
         c=1@A soft obs=full jnf n_etet
n_etee:  s=0@A soft sync=k:rise nowdt jnf e_etee
         c=1@A soft obs=full jf bad
n_eteet: s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf bad
n_eteete: s=D@A c=1@A shift sync=k:rise nowdt jmp v100010 ; "
n_etet:  s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf bad
n_etete: s=0@A soft sync=k:rise nowdt jnf e_etete
         c=1@A soft obs=full jf bad
n_etetet: s=D@A c=1@A shift sync=k:rise nowdt jmp v111010 ; .
n_ett:   s=0@A soft sync=k:rise nowdt jnf e_ett
         c=1@A soft obs=full jnf n_ettt
n_ette:  s=0@A soft sync=k:rise nowdt jnf e_ette
         c=1@A soft obs=full jf bad
n_ettet: s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf bad
n_ettete: s=D@A c=1@A shift sync=k:rise nowdt jmp v000001 ; @
n_ettt:  s=0@A soft sync=k:rise nowdt jnf e_ettt
         c=1@A soft obs=full jf bad
n_etttt: s=0@A soft sync=k:rise nowdt jnf e_etttt
         c=1@A soft obs=full jnf bad
n_etttte: c=D@A s=0@A shift sync=k:rise nowdt jmp v110010 ; '
n_t:     s=0@A soft sync=k:rise nowdt jnf e_t
         c=1@A soft obs=full jnf n_tt
n_te:    s=0@A soft sync=k:rise nowdt jnf e_te
         c=1@A soft obs=full jnf n_tet
n_tee:   s=0@A soft sync=k:rise nowdt jnf e_tee
         c=1@A soft obs=full jnf n_teet
n_teee:  s=0@A soft sync=k:rise nowdt jnf e_teee
         c=1@A soft obs=full jnf n_teeet
n_teeee: s=0@A soft sync=k:rise nowdt jnf e_teeee
         c=1@A soft obs=full jf bad
n_teeeet: c=D@A s=0@A shift sync=k:rise nowdt jmp v011010 ; -
n_teeet: c=D@A s=0@A shift sync=k:rise nowdt jmp v011110 ; =
n_teet:  s=0@A soft sync=k:rise nowdt jnf e_teet
         c=1@A soft obs=full jnf bad
n_teete: c=D@A s=0@A shift sync=k:rise nowdt jmp v111010 ; /
n_tet:   s=0@A soft sync=k:rise nowdt jnf e_tet
         c=1@A soft obs=full jnf n_tett
n_tete:  c=D@A s=0@A shift sync=k:rise nowdt jmp v100001 ; C
n_tett:  s=0@A soft sync=k:rise nowdt jnf e_tett
         c=1@A soft obs=full jnf bad
n_tette: s=0@A soft sync=k:rise nowdt jnf e_tette
         c=1@A soft obs=full jf bad
n_tettet: c=D@A s=0@A shift sync=k:rise nowdt jmp v001010 ; )
n_tt:    s=0@A soft sync=k:rise nowdt jnf e_tt
         c=1@A soft obs=full jnf n_ttt
n_tte:   s=0@A soft sync=k:rise nowdt jnf e_tte
         c=1@A soft obs=full jnf n_ttet
n_ttee:  s=0@A soft sync=k:rise nowdt jnf e_ttee
         c=1@A soft obs=full jnf n_tteet
n_tteee: c=D@A s=0@A shift sync=k:rise nowdt jmp v110110 ; 7
n_tteet: s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jf bad
n_tteett: s=D@A c=1@A shift sync=k:rise nowdt jmp v011010 ; ,
n_ttet:  c=D@A s=0@A shift sync=k:rise nowdt jmp v000101 ; Q
n_ttt:   s=0@A soft sync=k:rise nowdt jnf e_ttt
         c=1@A soft obs=full jnf n_tttt
n_ttte:  s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf bad
n_tttee: s=0@A soft sync=k:rise nowdt jnf e_tttee
         c=1@A soft obs=full jnf bad
n_ttteee: s=D@A c=1@A shift sync=k:rise nowdt jmp v101110 ; :
n_tttt:  s=0@A soft sync=k:rise nowdt jnf root
         c=1@A soft obs=full jnf n_ttttt
n_tttte: c=D@A s=0@A shift sync=k:rise nowdt jmp v001110 ; 9
n_ttttt: s=D@A c=1@A shift sync=k:rise nowdt jmp v000110 ; 0
e_sp:    s=D@A c=1@A shift obs=full jmp v000010 ; space
e_e:     c=D@A s=0@A shift obs=full jmp v010001 ; E
e_ee:    c=D@A s=0@A shift obs=full jmp v001001 ; I
e_eee:   c=D@A s=0@A shift obs=full jmp v100101 ; S
e_eeee:  s=D@A c=1@A shift obs=full jmp v001001 ; H
e_eeet:  s=D@A c=1@A shift obs=full jmp v110101 ; V
e_eet:   c=D@A s=0@A shift obs=full jmp v010101 ; U
e_et:    c=D@A s=0@A shift obs=full jmp v000001 ; A
e_ete:   s=D@A c=1@A shift obs=full jmp v100101 ; R
e_etee:  s=D@A c=1@A shift obs=full jmp v011001 ; L
e_etete: c=D@A s=0@A shift obs=full jmp v101010 ; +
e_ett:   c=D@A s=0@A shift obs=full jmp v110101 ; W
e_ette:  s=D@A c=1@A shift obs=full jmp v000101 ; P
e_ettt:  s=D@A c=1@A shift obs=full jmp v101001 ; J
e_etttt: c=D@A s=0@A shift obs=full jmp v000110 ; 1
e_t:     s=D@A c=1@A shift obs=full jmp v010101 ; T
e_te:    s=D@A c=1@A shift obs=full jmp v111001 ; N
e_tee:   s=D@A c=1@A shift obs=full jmp v010001 ; D
e_teee:  s=D@A c=1@A shift obs=full jmp v100001 ; B
e_teeee: s=D@A c=1@A shift obs=full jmp v110110 ; 6
e_teet:  s=D@A c=1@A shift obs=full jmp v001101 ; X
e_tet:   c=D@A s=0@A shift obs=full jmp v101001 ; K
e_tett:  c=D@A s=0@A shift obs=full jmp v001101 ; Y
e_tette: s=D@A c=1@A shift obs=full jmp v001010 ; (
e_tt:    c=D@A s=0@A shift obs=full jmp v011001 ; M
e_tte:   c=D@A s=0@A shift obs=full jmp v110001 ; G
e_ttee:  s=D@A c=1@A shift obs=full jmp v101101 ; Z
e_ttt:   c=D@A s=0@A shift obs=full jmp v111001 ; O
e_tttee: s=D@A c=1@A shift obs=full jmp v001110 ; 8
v000001: s=D@A shift obs=full jmp v00001
v000010: s=D@A shift obs=full jmp v00010
v000101: s=D@A shift obs=full jmp v00101
v000110: s=D@A shift obs=full jmp v00110
v001001: s=D@A shift obs=full jmp v01001
v001010: s=D@A shift obs=full jmp v01010
v001101: s=D@A shift obs=full jmp v01101
v001110: s=D@A shift obs=full jmp v01110
v010001: s=D@A shift obs=full jmp v10001
v010101: s=D@A shift obs=full jmp v10101
v010110: s=D@A shift obs=full jmp v10110
v011001: s=D@A shift obs=full jmp v11001
v011010: s=D@A shift obs=full jmp v11010
v011110: s=D@A shift obs=full jmp v11110
v100001: c=D@A shift obs=full jmp v00001
v100010: c=D@A shift obs=full jmp v00010
v100101: c=D@A shift obs=full jmp v00101
v100110: c=D@A shift obs=full jmp v00110
v101001: c=D@A shift obs=full jmp v01001
v101010: c=D@A shift obs=full jmp v01010
v101101: c=D@A shift obs=full jmp v01101
v101110: c=D@A shift obs=full jmp v01110
v110001: c=D@A shift obs=full jmp v10001
v110010: c=D@A shift obs=full jmp v10010
v110101: c=D@A shift obs=full jmp v10101
v110110: c=D@A shift obs=full jmp v10110
v111001: c=D@A shift obs=full jmp v11001
v111010: c=D@A shift obs=full jmp v11010
v111110: c=D@A shift obs=full jmp v11110
v00001:  s=D@A shift obs=full jmp v0001
v00010:  s=D@A shift obs=full jmp v0010
v00101:  s=D@A shift obs=full jmp v0101
v00110:  s=D@A shift obs=full jmp v0110
v01001:  s=D@A shift obs=full jmp v1001
v01010:  s=D@A shift obs=full jmp v1010
v01101:  s=D@A shift obs=full jmp v1101
v01110:  s=D@A shift obs=full jmp v1110
v10001:  c=D@A shift obs=full jmp v0001
v10010:  c=D@A shift obs=full jmp v0010
v10101:  c=D@A shift obs=full jmp v0101
v10110:  c=D@A shift obs=full jmp v0110
v11001:  c=D@A shift obs=full jmp v1001
v11010:  c=D@A shift obs=full jmp v1010
v11110:  c=D@A shift obs=full jmp v1110
v0001:   s=D@A shift obs=full jmp v001
v0010:   s=D@A shift obs=full jmp v010
v0101:   s=D@A shift obs=full jmp v101
v0110:   s=D@A shift obs=full jmp v110
v1001:   c=D@A shift obs=full jmp v001
v1010:   c=D@A shift obs=full jmp v010
v1101:   c=D@A shift obs=full jmp v101
v1110:   c=D@A shift obs=full jmp v110
v001:    s=D@A shift obs=full jmp v01
v010:    s=D@A shift obs=full jmp v10
v101:    c=D@A shift obs=full jmp v01
v110:    c=D@A shift obs=full jmp v10
v01:     s=D@A shift obs=full jmp v1
v10:     c=D@A shift obs=full jmp v0
v0:      s=D@A shift obs=full jmp last
v1:      c=D@A shift obs=full jmp last
last:    s=D@A shift st.A obs=full frame jmp root
bad:     s=0@A soft sync=k:rise nowdt jf bad      ; not in the table: on to its end
         jmp root

watch:   k=0@A s=0@A c=1@A
         sync=data:rise by=B nowdt
tone:    sync=data:fall by=B obs=track t=P0
         data=0@B by=B soft obs=full jf dash
         s=1@A c=0@A
         k=1@A
         k=0@A jmp pause
dash:    s=1@A c=1@A
         k=1@A
         k=0@A sync=data:fall by=B nowdt
pause:   sync=data:rise by=B obs=track t=P0
         data=0@B by=B soft obs=full jf tone      ; 1 unit
         s=0@A c=1@A
         k=1@A
         k=0@A t=P1
         sync=data:rise by=B obs=track t=P1       ; 2.8 to 3.2 units after the last tone
         data=0@B by=B soft obs=full jf tone      ; 3 units
         sync=data:rise by=B nowdt
         k=1@A
         k=0@A jmp tone
