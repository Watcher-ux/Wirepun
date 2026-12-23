; i2c_write listener, written by: python3 fit/fit.py uart_full:line i2c_write:sda --slot 26 --hold 2
.lanes sda scl
.opendrain scl sda
.bitorder msb
.errvec resync
.errvec.A abort
idle:  scl=1@A sda=1@A ld.A
       ldc c1,2
start: scl=1@A sda=0@A sync=sda:fall t=P0 nowdt
       scl=0@A sync=scl:fall t=P0
byte:  ldc c0,8
bit0:  sda=D@A t=P0
       scl=1@A sda=D@A shift sync=scl:rise t=P0
       scl=0@A sync=scl:fall t=P0 jnz c0,bit0
ack0:  sda=0@B t=P0 soft st.A
       scl=1@A sda=0@B sync=scl:rise t=P0
       scl=0@A sync=scl:fall t=P0 jnz c1,more
stop:  sda=0@A t=P0
       scl=1@A sda=0@A sync=scl:rise t=P0
       sda=1@A scl=1@A sync=sda:rise t=P0 frame jmp idle
more:  ld.A jmp byte
abort: scl=0@A t=P0
       sda=0@A t=P0
       scl=1@A t=P0
       sda=1@A t=P0 jmp idle
resync: scl=1@A sda=1@A sync=sda:rise nowdt soft jf resync
       jmp idle
