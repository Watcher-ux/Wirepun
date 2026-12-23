; spi_mode0 listener, written by: python3 fit/fit.py uart_full:line spi_mode0:mosi --slot 52
.lanes cs mosi miso sck
.bitorder msb
.errvec idle
idle:  cs=1@A sck=0@A ld.A
       miso=- ld.B
       ldc c0,8
sel:   cs=0@A sck=0@A mosi=D@A miso=D@B sync=cs:fall t=P0 nowdt
rise:  cs=0@A sck=1@A mosi=D@A miso=D@B shift sync=sck:rise t=P0
fall:  cs=0@A sck=0@A mosi=D@A miso=D@B sync=sck:fall t=P0 jnz c0,rise
desel: cs=1@A sck=0@A sync=cs:rise t=P0 st.A
       st.B frame jmp idle
