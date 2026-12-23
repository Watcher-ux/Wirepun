; uart_full listener, written by: python3 fit/fit.py uart_full:line i2c_write:sda --slot 26 --hold 2
.lanes line x1
.bitorder lsb
.errvec idle
idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=full jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
