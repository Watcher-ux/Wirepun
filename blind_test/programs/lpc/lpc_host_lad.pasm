; LPC host, LAD[3:0]. One engine makes all four data lines: a row drives one line with the next bit and lets the others hold,
; so a nibble goes out in 4 rows of 6 clocks, well before the next rising edge of LCLK. LCLK is 1 MHz = 60 clocks a cycle.
; lpc_host_clk.pasm (another engine, started on the same clock) makes LCLK and LFRAME#. Rising edges fall 6 clocks before
; each "clock n" below. One bus cycle per start of the two engines.
; The host's bytes: START|type (00 read, 02 write), address high, address low, for a write the data (low nibble first).
; The program decides on read or write from the type bit that it reads back from LAD1.
.lanes lad0 lad1 lad2 lad3
.bitorder msb
.period P0 29
.period P1 5
.period P2 32
.errvec stop
       ld.A ldc c1,2
       t=P2
; clock 1: START
       t=P1
       lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0
; clock 2: type
       t=P1
       lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0
       lad1=1@A rb soft t=1                      ; LAD1 still holds the type bit: flag = 0 = read
       ld.A jmp hi
; clocks 3 to 6: address
more:  ld.A t=P1
hi:    lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0
       t=P1
       lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0 jnz c1,more
       jf read
; WRITE. clocks 7, 8: data
       ld.A
       lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0
       t=1
       lad3=D@A shift t=P1
       lad2=D@A shift t=P1
       lad1=D@A shift t=P1
       lad0=D@A shift t=P1
       t=P0
       lad0=1@A lad1=1@A lad2=1@A lad3=1@A t=P0      ; clock 9: TAR, drive 1111
       t=P0
       lad0=1@B lad1=1@B lad2=1@B lad3=1@B soft t=P0 ; clock 10: let go
       t=P0
       lad0=0@B lad1=0@B lad2=0@B lad3=0@B t=P0      ; clock 11: SYNC must be 0000
stop:  frame halt
; READ
read:  lad0=1@A lad1=1@A lad2=1@A lad3=1@A t=P0      ; clock 7: TAR, drive 1111
       t=P0
       lad0=1@B lad1=1@B lad2=1@B lad3=1@B soft t=P0 ; clock 8: let go
       t=P0
       lad0=0@B lad1=0@B lad2=0@B lad3=0@B t=P0      ; clock 9: SYNC must be 0000
       t=P0
; clocks 10, 11: data
       lad3=D@B shift t=P1
       lad2=D@B shift t=P1
       lad1=D@B shift t=P1
       lad0=D@B shift t=P1
       t=P0
       t=P1
       lad3=D@B shift t=P1
       lad2=D@B shift t=P1
       lad1=D@B shift t=P1
       lad0=D@B shift t=P1
       st.B frame halt
