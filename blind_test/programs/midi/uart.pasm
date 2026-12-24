; General UART program, low bit first, any length. The first four rows are the repo's uart.pasm (8N1), unchanged. P0 = bit time - 1.
;   entry 0  role A sends what the host hands over (bytes back to back, a pause when the FIFO is empty); role B or MON receives,
;            re-centred on every edge, checks start and stop bit.
;   entry 4  the same with a parity bit: 8E1 (for 8O1 write parodd).
;   entry 9  "ans": role A, waits until `other` has moved and then been still for P1, then sends the host's bytes on `line` (8N1).
;            P1 / 2 must be longer than the longest stretch without an edge inside a request (9 bits + its pauses).
;   entry 11 one P2 of rest, then as entry 0: for a talker with a Partner, which would see an edge inside the start command late.
; The line can be any pad of the group: lane_offset. inv = 1 turns the line's polarity round.
.lanes line other
.bitorder lsb
.period P0 29
.errvec idle
idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle

pidle: line=1@A ld.A ldc c0,8
       line=0@A sync=line:fall nowdt t=P0 obs=full
pbit:  line=D@A shift t=P0 obs=track sync=line:any jnz c0,pbit
       line=D@A t=P0 obs=full pareven
       line=1@A t=P0 obs=half st.A frame jmp pidle

ans:   line=1@A sync=other:fall by=B nowdt
       line=1@A sync=other:any obs=track by=B t=P1 jmp idle
later: line=1@A t=P2 jmp idle
