; JTAG, one register access. Debug probe = row tx (role A), device = row rti (role B). Clock 60 MHz, P0 = half a tck period.
; Probe: gets the instruction byte and the data bytes. Bit 2 of the instruction tells it how long the data scan is (1 = IDCODE, 32 bits;
;   0 = DPACC/APACC, 35): it looks back at tdi (rb, soft) just after that bit, while tck is low; the flag holds to the end of the message.
;   The device's bits are stored too (tdo, in both scans), for the host to read after the run.
; The device needs about 18 clocks from a rise of tck to the fall (byte change), so tck high for 300 ns or more at 60 MHz.
; Device: a whole TAP state machine, one row per state: "wait for tck to rise, look at tms, go where the standard says". So the length of a
;   scan comes from tms, and pauses and resets work. Each row is named after the state in which it waits. Answer bytes from the host.
.lanes tck tms tdi tdo
.bitorder lsb
.period P0 29
.period P1 26
.period P2 599
.errvec.B rti
tx:    tck=0@A tms=0@A tdi=0@A ld.A
       tck=0@A t=P2
       tck=0@A tms=1@A t=P0                       ; edges 1, 2
       tck=1@A t=P0
       tck=0@A t=P0
       tck=1@A t=P0
       tck=0@A tms=0@A t=P0                       ; 3, 4
       tck=1@A t=P0
       tck=0@A t=P0
       tck=1@A t=P0 ldc c0,2
ibit:  tck=0@A tdi=D@A t=P0                       ; instruction bits 0, 1
       tck=1@A tdi=D@A tdo=D@B shift t=P0 jnz c0,ibit
       tck=0@A tdi=D@A t=P0                       ; bit 2
       tck=1@A tdi=D@A tdo=D@B shift t=P0
       tck=0@A t=1
       tdi=1@A rb soft t=1                        ; still sees bit 2: flag = it was 0 = 35 data bits
       tck=0@A tms=1@A tdi=D@A t=P1               ; bit 3
       tck=1@A tdi=D@A tdo=D@B shift st.B t=P0
       tck=0@A tdi=0@A t=P0                       ; 9, 10
       tck=1@A t=P0
       tck=0@A t=P0
       tck=1@A t=P0
       tck=0@A tms=0@A t=P0                       ; 11
       tck=1@A t=P0 ldc c1,4
       tck=0@A t=P0 jf e12                        ; 12
       tck=1@A t=P0 jnz c1,dby                    ; 32 bits: 3 bytes and the last one
e12:   tck=1@A t=P0                               ; 35 bits: 4 bytes and 3 bits
dby:   tck=0@A ld.A ldc c0,6
       tck=0@A tdi=D@A t=P1
       tck=1@A tdi=D@A tdo=D@B shift t=P0
dbit:  tck=0@A tdi=D@A t=P0
       tck=1@A tdi=D@A tdo=D@B shift t=P0 jnz c0,dbit
       tck=0@A tdi=D@A t=P0
       tck=1@A tdi=D@A tdo=D@B shift st.B t=P0 jnz c1,dby
       tck=0@A ld.A ldc c0,6                      ; the last 8 or 3 bits
       tck=0@A tdi=D@A t=P1 jf t35
       tck=1@A tdi=D@A tdo=D@B shift t=P0 jmp tbit
t35:   tck=1@A tdi=D@A tdo=D@B shift t=P0 ldc c0,1
tbit:  tck=0@A tdi=D@A t=P0
       tck=1@A tdi=D@A tdo=D@B shift t=P0 jnz c0,tbit
       tck=0@A tms=1@A tdi=D@A t=P0
       tck=1@A tdi=D@A tdo=D@B shift st.B t=P0
       tck=0@A tdi=0@A t=P0                       ; 13+N
       tck=1@A t=P0
       tck=0@A tms=0@A t=P0                       ; 14+N
       tck=1@A t=P0
       tck=0@A t=P0 frame jmp tx

tlr:   tms=0@A soft sync=tck:rise nowdt jf tlr    ; Test-Logic-Reset
rti:   tms=0@A soft sync=tck:rise nowdt jnf rti   ; Run-Test/Idle
sdr:   tms=0@A soft sync=tck:rise nowdt jf sir    ; Select-DR-Scan
       tms=0@A soft sync=tck:rise nowdt jf e1d    ; Capture-DR
       ld.B ldc c0,8
       jmp shd
cnt:   jnz c0,shd
       ld.B sta ldc c0,8                          ; next answer byte in, full data byte out
shd:   tdo=D@B sync=tck:fall nowdt                ; Shift-DR
       tms=0@A tdi=D@A tdo=D@B shift soft sync=tck:rise nowdt jnf cnt
e1d:   tdo=D@A soft sync=tck:fall nowdt           ; Exit1-DR: let go of tdo
       tms=0@A soft sync=tck:rise nowdt jf upd
pd:    tms=0@A soft sync=tck:rise nowdt jnf pd    ; Pause-DR
       tms=0@A soft sync=tck:rise nowdt jnf cnt   ; Exit2-DR
upd:   st.A frame                                 ; Update-DR
       tms=0@A soft sync=tck:rise nowdt jf sdr
       jmp rti
sir:   tms=0@A soft sync=tck:rise nowdt jf tlr    ; Select-IR-Scan
       tms=0@A soft sync=tck:rise nowdt jf e1i    ; Capture-IR
       tdo=1@B sync=tck:fall nowdt                ; Shift-IR: 1 0 0 0 ...
shi:   tms=0@A tdi=D@A shift soft sync=tck:rise nowdt jf e1i
sh0:   tdo=0@B sync=tck:fall nowdt jmp shi
e1i:   tdo=D@A soft sync=tck:fall nowdt           ; Exit1-IR
       tms=0@A soft sync=tck:rise nowdt jf upi
pi:    tms=0@A soft sync=tck:rise nowdt jnf pi    ; Pause-IR
       tms=0@A soft sync=tck:rise nowdt jnf sh0   ; Exit2-IR
upi:   st.A                                       ; Update-IR
       tms=0@A soft sync=tck:rise nowdt jf sdr
       jmp rti
