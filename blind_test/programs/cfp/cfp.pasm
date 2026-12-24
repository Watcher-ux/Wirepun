; CFP module on MDIO, clause 45: ADDRESS, READ and WRITE frames of 64 clocks, one after the other for as long as the host has bytes. From programs/mdio
; (clause 22): other start bits, frames in a row. Controller at row tx (role A, 54 MHz), module at row rx (role B, 60 MHz).
; Bytes from the controller's host for each frame: opcode (2 bits), port (5), device (5), 4 bits unused, then, but for a READ, the 16 bits. The program makes
; the clock, the 32 ones, the start 0 0, the turnaround and the letting go. It puts the first opcode bit on the spare wire h and
; reads it back (still the old level in the next row): the flag then holds to the branch, 1 bit = READ.
; A READ's data is taken at the very end of the low phase, about 390 ns after the edge that made the module change it; the bytes are stored.
; No module (no 0 in clock 48) counts one error and the frame goes on. P0 = half a clock, P1 = low phase in a READ less 3 clocks,
; P2 = rest of a low phase that began with a branch. Periods stay within 407 to 500 ns.
; The module wants at least 32 ones and 0 0, answers whatever its port address, and changes mdio right after the rising edges. It stores two bytes a
; frame, opcode (second bit), port, device (its bits 4, 3), and the last 8 bits, whose low 5 are the device, then the 16 bits of an ADDRESS or a WRITE.
; Not handled: opcode 1 0 (read, then next address) is answered as a READ, but the host can't tell it from an ADDRESS frame.
.lanes mdc mdio h
.bitorder msb
.period P0 10
.period P1 11
.period P2 5
.errvec.A tta
.errvec.B rx
tx:    mdc=0@A mdio=D@B h=1@A ld.A ldc c0,32
       mdc=0@A t=P0
tpre:  mdc=0@A mdio=1@A t=P0
       mdc=1@A t=P0 jnz c0,tpre
       mdc=0@A mdio=0@A t=P0                      ; start 0 0
       mdc=1@A t=P0
       mdc=0@A mdio=0@A t=P0
       mdc=1@A t=P0 ldc c0,7
       mdc=0@A mdio=D@A t=P0                      ; opcode, first bit
       mdc=1@A h=D@A shift t=P0 ldc c1,2
       h=1@A rb soft                              ; flag = WRITE
t7:    mdc=0@A mdio=D@A t=P0
       mdc=1@A mdio=D@A shift t=P0 jnz c0,t7
       mdc=0@A ld.A ldc c0,4
t4:    mdc=0@A mdio=D@A t=P0
       mdc=1@A mdio=D@A shift t=P0 jnz c0,t4
       mdc=0@A jf twr
       mdc=0@A mdio=D@B t=P2                      ; READ: let go
       mdc=1@A mdio=D@B t=P0                      ; clock 47
       mdc=0@A mdio=D@B t=P1
       mdc=0@A mdio=0@B                           ; the PHY's 0
tta:   mdc=1@A mdio=D@B t=P0 ldc c0,8             ; clock 48
trbit: mdc=0@A mdio=D@B t=P1
trs:   mdc=0@A mdio=D@B shift
       mdc=1@A mdio=D@B t=P0 jnz c0,trbit
       mdc=0@A mdio=D@B st.B jnz c1,trb
       jmp tend
trb:   mdc=0@A mdio=D@B ldc c0,8
       jmp trs
twr:   mdc=0@A mdio=1@A t=P2                      ; WRITE: turnaround 1 0
       mdc=1@A t=P0
       mdc=0@A mdio=0@A t=P0
       mdc=1@A t=P0 ld.A ldc c0,8
twbit: mdc=0@A mdio=D@A t=P0
twh:   mdc=1@A mdio=D@A shift t=P0 jnz c0,twbit
       mdc=0@A jnz c1,twb
tend:  mdc=0@A mdio=D@B t=P0 frame jmp tx
twb:   mdc=0@A ld.A ldc c0,8
       mdc=0@A mdio=D@A t=P2 jmp twh

rwr:   sync=mdc:rise nowdt
       sync=mdc:rise nowdt
rwb:   ldc c0,8
rwbit: mdio=D@A shift sync=mdc:rise nowdt jnz c0,rwbit
       st.A jnz c1,rwb
rx:    frame ldc c0,32
rpre:  mdio=1@A soft sync=mdc:rise nowdt jf rx
       jnz c0,rpre
rst0:  mdio=1@A soft sync=mdc:rise nowdt jnf rst0  ; more ones are fine
       mdio=0@A soft sync=mdc:rise nowdt jf rx
       mdio=1@A soft sync=mdc:rise nowdt ldc c0,8  ; first opcode bit: flag = it is 0 = ADDRESS or WRITE
r8:    mdio=D@A shift sync=mdc:rise nowdt jnz c0,r8  ; second opcode bit, port, two bits of the device
       st.A ldc c0,3
r3:    mdio=D@A shift sync=mdc:rise nowdt jnz c0,r3  ; the last 5 bits of this byte are the device
       st.A ldc c1,2
       jf rwr
       mdio=0@B ld.B sync=mdc:rise nowdt          ; after clock 47
rrb:   ldc c0,8
rrbit: mdio=D@B shift sync=mdc:rise nowdt jnz c0,rrbit
       jnz c1,rrb2
       mdio=D@A sync=mdc:rise nowdt jmp rx        ; after clock 64: let go
rrb2:  ld.B jmp rrb
