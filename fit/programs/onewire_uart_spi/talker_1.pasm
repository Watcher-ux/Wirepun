; uart_full talker, written by: python3 fit/fit.py uart_full:line spi_mode0:mosi --slot 52
.lanes cs line miso sck
.opendrain cs line miso sck
.bitorder lsb
.errvec idle
idle:  line=1@A ld.A
       line=0@A cs=0@B by=B sync=cs:fall nowdt obs=full t=P0 ldc c0,2
l2:    line=1@A t=P0 jnz c0,l2
       line=0@A t=P1 ldc c0,8
l1:    line=1@A t=P2
       line=D@A t=P1 shift jnz c0,l1
       line=1@A t=P0 frame jmp idle
