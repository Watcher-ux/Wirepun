; ST7735 display, 4-wire serial. One file: controller = engine 0 at row tx (clk, mosi) and engine 1 at row sel (cs, dc), both role A on the
; same pads; display = one engine at row rx (role MON, takes in mosi and dc side by side). Clock 48 MHz, P0 = 125 ns, P1 = 2 us.
; Engine 0 sends whatever bytes it gets and shows engine 1 the start by pulling cs low. Engine 1 then drives dc: 0 for eight clocks, the
; command, then 1; it holds cs low until clk has stood still for about 2 us (track restarts or ends at every rising edge): the end of
; the message without knowing its length (the host hands over the next message after that). Low wins on cs.
; The display checks that cs is low at every clock. Not handled: cs going high inside a byte does not reset the bit count.
.lanes cs clk mosi dc
.bitorder msb
.errvec rx
tx:    cs=1@A clk=0@A mosi=0@A ld.A ldc c0,8
       cs=0@A t=P0
tbit:  clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,tbit
       clk=0@A t=P0 jmp tx

sel:   cs=1@A dc=1@A ldc c0,8
       dc=0@A sync=cs:fall by=B nowdt
cmd:   cs=0@A sync=clk:fall by=B nowdt jnz c0,cmd
hold:  cs=0@A dc=1@A sync=clk:rise obs=track by=B t=P1 jmp sel

rx:    ldc c0,7
rbit:  cs=0@A mosi=D@A dc=D@B shift sync=clk:rise nowdt jnz c0,rbit
       cs=0@A mosi=D@A dc=D@B shift sync=clk:rise nowdt st.B ldc c0,7   ; dc's level at the 8th clock is the last bit
       st.A frame jmp rbit
