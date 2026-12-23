; uart_full talker, written by: python3 fit/fit.py uart_full:line i2c_write:sda --slot 26 --hold 2
.lanes line scl
.opendrain line scl
.bitorder lsb
.errvec idle
idle:  line=1@A ld.A
       line=0@A t=P0
       line=0@A t=1
       line=0@A t=P0 ldc c0,4
l3:    line=1@A t=P0 jnz c0,l3
       line=0@A t=P1 ldc c0,8
l1:    line=1@A t=P2
       line=D@A t=P1 shift jnz c0,l1
       line=1@A t=P2
       line=1@A t=P2 ldc c0,3
l5:    line=1@A t=P0 jnz c0,l5
       line=0@A t=P0
       line=0@A t=P0 ldc c0,4
l4:    line=1@A t=P0 jnz c0,l4
       line=0@A t=P1
       line=1@A t=P2 ld.A ldc c0,7
l2:    line=D@A t=P1 shift
       line=1@A t=P2 jnz c0,l2
       line=D@A t=P1 shift
       line=1@A t=P0 frame jmp idle
