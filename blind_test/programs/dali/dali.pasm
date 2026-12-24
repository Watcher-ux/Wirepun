; DALI, controller (row tx, role A) and lamp gear (row rx, role B). Clock 1 MHz, Te = 417 clocks.
; The program makes start bit, Manchester code, stop condition and the 7 ms before an answer; the host hands over the two bytes.
; Manchester with "NOT bit" first and no branch: shift the bit out on the spare wire h, so that it is alone in the parity flop, then
; send odd parity (= NOT bit) for one Te and even parity (= bit) for the next. ldc c1 only clears the parity.
; Receiving: every bit has an edge in its middle. The level half a Te after it is the bit; the next edge that counts comes 2 Te after it.
; Periods: A: P0 Te, P1 rest of the second half, P2 window for the answer. B: P0, P1 the same, P2 rest of the 7 ms.
; The gear's program stops at "answer" until the host gives it a byte: silence is simply no byte, but the next frame then goes unread.
.lanes dali h
.opendrain dali
.bitorder msb
.period P0 416
.period P1 403
.period P2 7500
.errvec.A tx
.errvec.B rx
tx:    dali=1@A ld.A                              ; controller: address byte
       dali=0@A t=P0                              ; start bit: a 1
       dali=1@A ldc c0,8 t=P1
t1:    ldc c1,1
       h=D@A shift
       dali=D@A parodd t=P0
       dali=D@A pareven t=P1
       jnz c0,t1
       ld.A ldc c0,8                              ; data byte
t2:    ldc c1,1
       h=D@A shift
       dali=D@A parodd t=P0
       dali=D@A pareven t=P1
       jnz c0,t2
       ldc c0,4
tstop: dali=1@B t=P0 jnz c0,tstop                 ; stop condition: 4 Te let go
       sync=dali:fall by=B obs=track t=P2         ; an answer starts 5.4 to 9.2 ms after the frame, or not at all
       dali=1@B by=B soft obs=full
       jnf tx
       sync=dali:rise by=B obs=full t=P0          ; middle of its start bit
       by=B obs=half t=P0 ldc c0,8
tr:    dali=D@B shift sync=dali:any by=B obs=full t=P0
       by=B obs=half t=P0 jnz c0,tr
       st.B jmp tx

rx:    dali=1@B sync=dali:fall nowdt              ; gear: start bit
       sync=dali:rise obs=full t=P0
       obs=half t=P0 ldc c0,8
r1:    dali=D@A shift sync=dali:any obs=full t=P0
       obs=half t=P0 jnz c0,r1
       st.A ldc c0,8
r2:    dali=D@A shift sync=dali:any obs=full t=P0
       obs=half t=P0 jnz c0,r2
       st.A frame
       obs=full t=P2
answer: ld.B
       dali=0@B by=B t=P0
       dali=1@B by=B ldc c0,8 t=P1
r3:    ldc c1,1
       h=D@B by=B shift
       dali=D@B by=B parodd t=P0
       dali=D@B by=B pareven t=P1
       jnz c0,r3
       dali=1@B by=B t=P0 jmp rx
