; HDMI-CEC follower: takes every message, acknowledges each block unless the destination is 15 (broadcast).
; Role B. Clock 1 MHz. P0 = 2 x 1.05 ms (rows with obs=half sample 1.05 ms after the fall), P1 = 1.5 ms ACK, P2 = 2 x 2.6 ms.
; Where the program is says whether the message is directed (rows d...) or broadcast (rows b...).
.lanes cec x y z
.opendrain cec
.bitorder msb
.period P0 2100
.period P1 1499
.period P2 5200
idle:  cec=1@B
       cec=0@A sync=cec:fall nowdt t=P2 obs=half soft jf idle     ; still low after 2.6 ms: a start bit
       ldc c0,4
src:   cec=D@A shift sync=cec:fall nowdt t=P0 obs=half jnz c0,src ; initiator's address
       ldc c0,4
dst:   cec=D@A shift sync=cec:fall nowdt t=P0 obs=half            ; destination
       cec=1@A soft obs=full t=1 jf dnext                         ; a 0 in it: not 15, so directed
       jnz c0,dst
; broadcast
bstor: st.A
       cec=1@A soft sync=cec:fall nowdt t=P0 obs=half jf bmore    ; EOM
       sync=cec:fall nowdt t=P0 obs=half frame jmp idle           ; ACK bit: keep off
bmore: sync=cec:fall nowdt t=P0 obs=half
       ldc c0,8
bbit:  cec=D@A shift sync=cec:fall nowdt t=P0 obs=half jnz c0,bbit
       jmp bstor
; directed
dbit:  cec=D@A shift sync=cec:fall nowdt t=P0 obs=half
dnext: jnz c0,dbit
       st.A
       cec=1@A soft sync=cec:fall nowdt t=P0 obs=half jf dmore    ; EOM
       cec=0@B sync=cec:fall nowdt t=P1 obs=full                  ; ACK: low until 1.5 ms after the fall
       frame jmp idle
dmore: cec=0@B sync=cec:fall nowdt t=P1 obs=full
       cec=1@B ldc c0,8
       jmp dbit
