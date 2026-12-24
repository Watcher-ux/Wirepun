; LPC device: takes an I/O read or write, answers SYNC, read data and the first TAR clock.
; An engine sees 4 pads and must drive all four LAD lines, so it can't see LCLK or LFRAME#: it works from LAD alone, for LCLK = 1 MHz
; (60 clocks a cycle at 60 MHz). LAD0 falling is START. START may come at any phase before the first rising edge when LCLK stood still,
; so START is not used as the time base: the first line that goes back to 1 is, because lines change just after a rising edge. Everything
; before that change was 0000. Which clock it belongs to follows from the time since START (windows of 60 clocks). One always comes:
; a write has type 0010, a read has 1111 in clock 7. A window polls the lines every 12 clocks.
; From the change on time is counted: 60 clocks a nibble, lines read 9 to 35 clocks after they change.
.lanes lad0 lad1 lad2 lad3
.bitorder msb
.period P0 44
.period P2 59
.errvec idle
idle:  sync=lad0:fall nowdt obs=full t=1 ldc c1,3
       by=B t=1
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
       lad3=D@A shift by=B t=1                   ; empty SR_A: LAD3 is 0 in START and in both types
; still no line at 1: clock 2 (type), only LAD1 can rise = write
       ldc c0,3 by=B t=1
p0:    lad1=0@A soft by=B t=1 jf w2
       by=B t=1 jnz c0,p0
       lad1=0@A soft by=B t=1 jf w2
       by=B t=1
; the type was 0000 = read, clock 3
       ldc c0,4 st.A by=B t=1
p1:    lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r3
       by=B t=1 jnz c0,p1
       lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r3
       by=B t=1
; clock 4
       ldc c0,4 by=B t=1
p2:    lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r4
       by=B t=1 jnz c0,p2
       lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r4
       by=B t=1
; clock 5
       ldc c0,4 st.A by=B t=1
p3:    lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r5
       by=B t=1 jnz c0,p3
       lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r5
       by=B t=1
; clock 6
       ldc c0,4 by=B t=1
p4:    lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r6
       by=B t=1 jnz c0,p4
       lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r6
       by=B t=1
; clock 7
       ldc c0,4 st.A by=B t=1
p5:    lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r7
       by=B t=1 jnz c0,p5
       lad0=0@A lad1=0@A lad2=0@A lad3=0@A soft by=B t=1 jf r7
       by=B t=1
       jmp idle                                  ; not a cycle
; READ, in step with the clock
r3:    by=B t=1                                  ; clock 3
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       by=B t=P0
r4:    by=B t=1                                  ; clock 4
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       st.A by=B t=P0
r5:    by=B t=1                                  ; clock 5
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       by=B t=P0
r6:    by=B t=1                                  ; clock 6
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       st.A by=B t=P0
r7:    ld.B by=B t=P2                            ; clock 7: TAR; load the answer
       by=B t=P2                                 ; clock 8
       lad0=0@B lad1=0@B lad2=0@B lad3=0@B by=B t=P2 ; clock 9: SYNC
       lad3=D@B shift by=B t=1
       lad2=D@B shift by=B t=1
       lad1=D@B shift by=B t=1
       lad0=D@B shift by=B t=1
       by=B t=1                                  ; clock 10: data bits 3-0
       by=B t=P0
       lad3=D@B shift by=B t=1
       lad2=D@B shift by=B t=1
       lad1=D@B shift by=B t=1
       lad0=D@B shift by=B t=1
       by=B t=1                                  ; clock 11: data bits 7-4
       by=B t=P0
       jmp tar
; WRITE, in step with the clock
w2:    by=B t=1                                  ; clock 2: type
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       st.A by=B t=P0
wb:    by=B t=1                                  ; clocks 3 to 8: address, then data low nibble first
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       by=B t=P0
       by=B t=1
       lad3=D@A shift by=B t=1
       lad2=D@A shift by=B t=1
       lad1=D@A shift by=B t=1
       lad0=D@A shift by=B t=1
       st.A by=B t=P0 jnz c1,wb
       by=B t=P2                                 ; clocks 9, 10: TAR
       by=B t=P2
       lad0=0@B lad1=0@B lad2=0@B lad3=0@B by=B t=P2 ; clock 11: SYNC
tar:   lad0=1@B lad1=1@B lad2=1@B lad3=1@B by=B t=P2 ; clock 12: TAR, drive 1111
       lad0=1@A lad1=1@A lad2=1@A lad3=1@A frame jmp idle ; let go
