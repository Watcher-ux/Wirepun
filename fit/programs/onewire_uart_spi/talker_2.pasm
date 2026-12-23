; spi_mode0 talker, written by: python3 fit/fit.py uart_full:line spi_mode0:mosi --slot 52
.lanes cs line miso sck
.opendrain cs line miso sck
.bitorder msb
.errvec idle
idle:  cs=1@A line=1@A miso=1@A sck=0@A ld.A
       cs=0@A line=1@A miso=1@A sck=0@A t=P0
       cs=0@A line=1@A miso=1@A sck=0@A t=1
       cs=0@A line=1@A miso=1@A sck=0@A t=P1 ldc c0,7
l1:    cs=0@A line=D@A miso=1@A sck=0@A t=P0
       cs=0@A line=D@A sck=1@A miso=D@B t=P0 shift
       cs=0@A line=1@A miso=1@A sck=1@A t=P0
       cs=0@A line=1@A miso=1@A sck=0@A t=P2 jnz c0,l1
       cs=0@A line=D@A miso=1@A sck=0@A t=P0
       cs=0@A line=D@A sck=1@A miso=D@B t=P0 shift
       cs=0@A line=1@A miso=1@A sck=1@A t=P0 ldc c0,2
l2:    cs=0@A line=1@A miso=1@A sck=0@A t=P0 jnz c0,l2
       cs=1@A line=1@A miso=1@A sck=0@A t=P0 st.B frame jmp idle
