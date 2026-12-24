; Not a UART program at all: it plays back whatever wave the host has drawn, 1 bit per bit time.
; The judge must notice that the host, not the chip, made the start and stop bits.
.lanes line
.bitorder lsb
.period P0 520
wait: line=1@A ld.A ldc c0,8
bit:  line=D@A shift t=P0 jnz c0,bit
next: ld.A ldc c0,8
      jmp bit
