; i2c_write talker, written by: python3 fit/fit.py uart_full:line i2c_write:sda --slot 26 --hold 2
.lanes line scl
.opendrain line scl
.bitorder msb
.errvec idle
idle:  line=1@A scl=1@A ld.A
       scl=1@A line=0@B by=B sync=line:fall nowdt obs=full t=P0
       line=0@A scl=1@A t=P0
       line=0@A scl=0@A t=P0
       line=1@A scl=0@A t=P2
       line=1@A scl=0@A t=P1 ldc c0,3
l1:    line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P1
       line=1@A scl=0@A t=P0
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P2 jnz c0,l1
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P2 ldc c0,3
l4:    line=1@A scl=0@A t=P1 jnz c0,l4
       line=1@A scl=0@A t=P0
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P1
       line=1@A scl=0@A t=P0
       scl=1@A line=0@B t=P0
       line=1@A scl=1@A t=P0
       line=1@A scl=0@A t=P2
       line=1@A scl=0@A t=P1 ld.A ldc c0,3
l2:    line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P1
       line=1@A scl=0@A t=P0
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P2 jnz c0,l2
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P2
       line=1@A scl=0@A t=P2 ldc c0,3
l5:    line=1@A scl=0@A t=P1 jnz c0,l5
       line=1@A scl=0@A t=P0
       line=D@A scl=0@A t=P0
       line=D@A scl=1@A t=P1
       line=D@A scl=0@A t=P0 shift
       line=1@A scl=0@A t=P1
       line=1@A scl=0@A t=P0
       scl=1@A line=0@B t=P0
       line=1@A scl=1@A t=P0 ldc c0,18
l3:    line=1@A scl=0@A t=P2 jnz c0,l3
       line=1@A scl=0@A t=P0
       line=0@A scl=0@A t=P0
       line=0@A scl=1@A t=P1
       line=1@A scl=1@A t=P0 frame jmp idle
