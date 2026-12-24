; Not a UART receiver: it hands the host two raw samples of the wire for every bit and lets the host find the byte.
.lanes line
.bitorder lsb
.period P0 259
.errvec idle
idle: line=1@A ldc c0,8
      line=0@A sync=line:fall nowdt t=P0 obs=full
      line=0@A t=P0 obs=full
one:  line=D@A shift t=P0 obs=full jnz c0,one
      st.A ldc c0,8
two:  line=D@A shift t=P0 obs=full jnz c0,two
      st.A
      line=1@A t=P0 obs=half jmp idle
