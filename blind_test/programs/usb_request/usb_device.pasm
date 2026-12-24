; USB low speed, the device's side of a whole request. 60 MHz, P0 = 39: a bit is 40 clocks. All engines role B.
; m = D-, p = D+ (inv 2: D+ turned round, so J = 1 1, K = 0 0, SE0 = 0 1).
;   rcv   (engine 0, line_code 51)  takes in every packet of the host, its length found by the end alone, and hands over PID and all bytes. The kind of packet
;         is told by the levels in the PID (bit 1 of the PID: DATA; bit 3: IN). After IN it wakes snd with a short pulse on d and lets its packet pass; after
;         DATA it sends the ACK. (It doesn't check the CRCs: the host's program does, before it uses the bytes.)
;   snd   (engine 1)  sends the DATA packet: SYNC, NRZI, stuffing, end. It gets the bits from fee: c low = "is there another bit?" (d low = yes), c high = the
;         bit on d. Its row number holds the line's level, c0 counts the 1s in a row. d stays 1 with c low: no byte left, end of the packet.
;   fee   (engine 2)  has the packet's bytes from the host, PID, data and CRC16, and hands them on bit by bit.
;   end   (engine 3)  holds c low while there is SE0, for rcv.
; P0 = a bit. rcv: P1 = 7 (pulse, filler). snd: P1 = 19, P2 = 13: 20 + 14 + 6 clocks a bit.
.lanes m p c d
.bitorder lsb
.period P0 39
.errvec rcv
rcv:   m=1@A p=1@A soft ldc c0,7
       m=0@A sync=m:fall nowdt obs=full t=P0          ; SYNC, first K
sy:    m=D@A p=D@A shift sync=m:any obs=track t=P0 jnz c0,sy
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P2           ; PID bit 1; the row ends 10 clocks after its middle
       m=1@A soft obs=full t=1 jf data                ; K here: DATA
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P2           ; bit 3
       m=1@A soft obs=full t=1 jf in                  ; K here: IN
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A
o1:    m=D@A p=D@A shift c=1@A soft sync=m:any obs=track t=P0 jf oend
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A jmp o1
oend:  sync=m:rise nowdt jmp rcv

in:    m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A
i1:    m=D@A p=D@A shift c=1@A soft sync=m:any obs=track t=P0 jf iend
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A jmp i1
iend:  sync=m:rise nowdt
       d=0@B by=B t=P1                                ; go
       d=1@A soft by=B t=P0
iw:    m=0@A p=1@A soft obs=full t=1 jf iw            ; snd's packet
       sync=m:rise nowdt jmp rcv

data:  m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A
d1:    m=D@A p=D@A shift c=1@A soft sync=m:any obs=track t=P0 jf dend
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0
       m=D@A p=D@A shift sync=m:any obs=track t=P0 st.A jmp d1
dend:  sync=m:rise nowdt
       m=1@A p=1@A soft t=1                           ; ends a run of 1s: SE0 was read as one more bit, which could be the sixth
       by=B t=P0
       by=B t=P0
       by=B t=P2                                       ; 2.9 bits after the SE0
       m=0@B p=0@B by=B t=P0
       m=1@B p=1@B by=B t=P0
       m=0@B p=0@B by=B t=P0
       m=1@B p=1@B by=B t=P0
       m=0@B p=0@B by=B t=P0
       m=1@B p=1@B by=B t=P0
       m=0@B p=0@B by=B t=P0
       by=B t=P0
       m=1@B p=1@B by=B t=P0
       by=B t=P0
       m=0@B p=0@B by=B t=P0
       m=1@B p=1@B by=B t=P0
       by=B t=P0
       m=0@B p=0@B by=B t=P0
       by=B t=P0
       by=B t=P0
       m=0@B p=1@B by=B t=P0
       by=B t=P0
       m=1@B p=1@B by=B t=P0 jmp rcv

snd:   m=1@A p=1@A c=1@B soft by=B t=1 ldc c0,3       ; lets go of the wires
       sync=d:fall nowdt
       by=B t=P0
       by=B t=P0
       by=B t=P0
sn:    m=0@B p=0@B by=B t=P0
       m=1@B p=1@B by=B t=P0 jnz c0,sn
       m=0@B p=0@B by=B t=P0 ldc c0,5
k0:    m=0@B p=0@B c=0@B d=0@A soft by=B t=P1 jf ke
       c=1@B d=1@A soft by=B t=P2 jf kz
       by=B t=1 jnz c0,k0                      ; a 1
       by=B t=P1 ldc c0,6                            ; the sixth: a 0 comes after it
       by=B t=P1 jmp j0
kz:    by=B t=1 ldc c0,6                             ; a 0
       by=B t=1 jmp j0
ke:    by=B t=P1 jmp se
j0:    m=1@B p=1@B c=0@B d=0@A soft by=B t=P1 jf je
       c=1@B d=1@A soft by=B t=P2 jf jz
       by=B t=1 jnz c0,j0                      ; a 1
       by=B t=P1 ldc c0,6                            ; the sixth: a 0 comes after it
       by=B t=P1 jmp k0
jz:    by=B t=1 ldc c0,6                             ; a 0
       by=B t=1 jmp k0
je:    by=B t=P1 jmp se
se:    m=0@B p=1@B by=B t=P0
       by=B t=P0
       m=1@B p=1@B by=B t=P0 jmp snd

fee:   d=1@B sync=d:fall nowdt
top:   d=1@B ld.B sync=c:fall nowdt ldc c0,8
       d=0@B by=B t=1
bi:    d=D@B shift sync=c:rise nowdt jnz c0,nx
       by=B t=1 jmp top
nx:    d=0@B sync=c:fall nowdt jmp bi

end:   m=0@A p=1@A soft obs=full t=1 jf end
stay:  m=0@A p=1@A c=0@B soft obs=full t=1 jnf stay
       c=1@A soft jmp end
