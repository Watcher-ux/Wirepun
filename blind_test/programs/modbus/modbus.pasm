; Modbus RTU, 8E1, low bit first. P0 = bit - 1. The receiving and sending rows are those of the general uart.pasm (arm_etmv3, 8E1), with these helpers:
;   first (role A, client)  one P2 of rest, then its bytes; `busy` is low while it has some
;   more  (role A, client)  request bytes 17 on: starts when busy has been up for a bit, so about 2 bits after the first 16
;   recv  (role B or MON)   takes in the bytes on the lane tx (lane_offset 1: rx)
;   ans   (role A, server)  finds the request's end by itself, tx still for P1 after its last edge, and sends the host's answer on rx.
;                           P1 / 2 = 28 bits is longer than any stretch inside a frame (9 ones + 16.5 bits of rest); the answer comes 46 to 55 bits after the stop bit.
.lanes tx rx busy
.bitorder lsb
.errvec recv
.errvec.A first
first: tx=1@A busy=1@A t=P2
fidle: tx=1@A busy=1@A ld.A t=1 ldc c0,8
       tx=0@A busy=0@A t=P0
fbit:  tx=D@A shift t=P0 jnz c0,fbit
       tx=D@A t=P0 pareven
       tx=1@A t=P0 jmp fidle

more:  tx=1@A ld.A t=1 ldc c0,8                      ; stands here if there is no byte 17
       sync=busy:fall by=B nowdt
wait:  busy=1@B soft obs=full t=P0 by=B jf wait
       busy=1@B soft obs=full t=P0 by=B jf wait      ; up twice, a bit apart: not just the moment between two bytes
mbyte: tx=0@A t=P0
mbit:  tx=D@A shift t=P0 jnz c0,mbit
       tx=D@A t=P0 pareven
       tx=1@A t=P0
       ld.A t=1 ldc c0,8
       jmp mbyte t=1

recv:  tx=1@A ld.A ldc c0,8
       tx=0@A sync=tx:fall nowdt t=P0 obs=full
rbit:  tx=D@A shift t=P0 obs=track sync=tx:any jnz c0,rbit
       tx=D@A t=P0 obs=full pareven
       tx=1@A t=P0 obs=half st.A frame jmp recv

ans:   rx=1@A sync=tx:fall by=B nowdt
       rx=1@A sync=tx:any obs=track by=B t=P1
aidle: rx=1@A ld.A t=1 ldc c0,8
       rx=0@A t=P0
abit:  rx=D@A shift t=P0 jnz c0,abit
       rx=D@A t=P0 pareven
       rx=1@A t=P0 jmp aidle
