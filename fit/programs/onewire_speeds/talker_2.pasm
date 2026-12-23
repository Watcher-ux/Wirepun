; uart_full talker, written by: python3 fit/fit.py uart_full:line uart_full:line --slot 26
.lanes line
.opendrain line
.bitorder lsb
.errvec idle
idle:  line=1@A ld.A
       line=0@B by=B sync=line:fall nowdt obs=full t=P0 ldc c0,3
l2:    line=0@A t=P0 jnz c0,l2
       line=1@A t=P1
       line=1@A t=P0
       line=0@A t=P1 ldc c0,8
l1:    line=1@A t=P2
       line=D@A t=P1 shift jnz c0,l1
       line=1@A t=P0 frame jmp idle
