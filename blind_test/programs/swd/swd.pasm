; SWD, one transfer. Host at row tx (role A), target at row rx (role B). Clock 40 MHz, P0 = half a swclk period of the host.
; The host software gives request byte, data bytes and a byte with the data's parity bit; clock, turnarounds, acknowledge, the
; order of things and the idle cycles are the program's. The third bit (RnW) decides about the rest: the host's program looks at it on
; the spare wire h (rb, soft: the row after still sees the old level), the target's on swdio; the flag then holds to the branch.
; The host takes the target's bits while swclk is low. The parity bit read or received is stored as a last byte, for the host software.
.lanes swclk swdio h
.bitorder lsb
.period P0 19
.errvec.A tend
.errvec.B rx
tx:    swclk=0@A swdio=0@A ld.A ldc c0,3
treq:  swclk=0@A swdio=D@A t=P0                   ; start, APnDP, RnW
       swclk=1@A swdio=D@A h=D@A shift t=P0 jnz c0,treq
       h=1@A rb soft ldc c0,5                     ; flag = RnW was 0 = write
treq2: swclk=0@A swdio=D@A t=P0
       swclk=1@A swdio=D@A shift t=P0 jnz c0,treq2
       swclk=0@A swdio=D@B t=P0                   ; let go
       swclk=1@A swdio=D@B t=P0                   ; clock 9
       swclk=0@A swdio=1@B t=P0                   ; acknowledge 1 0 0, anything else is an error
       swclk=1@A swdio=D@B t=P0
       swclk=0@A swdio=0@B t=P0
       swclk=1@A swdio=D@B t=P0
       swclk=0@A swdio=0@B t=P0
       swclk=1@A swdio=D@B t=P0 ldc c1,4          ; clock 12
       jf twr
trb:   ldc c0,8
trbit: swclk=0@A swdio=D@B shift t=P0             ; read: data
       swclk=1@A swdio=D@B t=P0 jnz c0,trbit
       st.B jnz c1,trb
       swclk=0@A swdio=D@B shift t=P0             ; parity
       swclk=1@A swdio=D@B st.B t=P0              ; clock 45
       swclk=0@A swdio=D@B t=P0
       swclk=1@A swdio=D@B t=P0 jmp tend          ; clock 46
twr:   swclk=0@A swdio=D@B t=P0
       swclk=1@A swdio=D@B t=P0                   ; clock 13
twb:   ld.A ldc c0,8
twbit: swclk=0@A swdio=D@A t=P0                   ; write: data
       swclk=1@A swdio=D@A shift t=P0 jnz c0,twbit
       jnz c1,twb
       ld.A
       swclk=0@A swdio=D@A t=P0                   ; parity
       swclk=1@A swdio=D@A t=P0                   ; clock 46
tend:  ldc c0,10
tidle: swclk=0@A swdio=0@A t=P0
       swclk=1@A swdio=0@A t=P0 jnz c0,tidle
       swclk=0@A swdio=0@A t=P0 frame jmp tx

rx:    swdio=D@A shift sync=swclk:rise nowdt      ; every clock, until a start bit
       swdio=1@A soft obs=full
       jf rx
       swdio=D@A shift sync=swclk:rise nowdt
       swdio=D@A shift sync=swclk:rise nowdt
       swdio=1@A soft obs=full ldc c0,5           ; flag = write
rreq:  swdio=D@A shift sync=swclk:rise nowdt jnz c0,rreq
       st.A ldc c1,4
       swdio=1@B sync=swclk:rise nowdt            ; clocks 9 to 11: acknowledge
       swdio=0@B sync=swclk:rise nowdt
       swdio=0@B sync=swclk:rise nowdt
       jf rwr
rrb:   ld.B ldc c0,8
rrbit: swdio=D@B shift sync=swclk:rise nowdt jnz c0,rrbit   ; read: 32 bits from clock 12 on
       jnz c1,rrb
       ld.B
       swdio=D@B sync=swclk:rise nowdt            ; parity, clock 44
       swdio=D@A sync=swclk:rise nowdt            ; let go
       sync=swclk:rise nowdt frame jmp rx         ; clock 46: nobody drives
rwr:   swdio=D@A sync=swclk:rise nowdt            ; clock 12: let go
       sync=swclk:rise nowdt
rwb:   ldc c0,8
rwbit: swdio=D@A shift sync=swclk:rise nowdt jnz c0,rwbit
       st.A jnz c1,rwb
       swdio=D@A shift sync=swclk:rise nowdt      ; parity, into bit 7
       st.A frame jmp rx
