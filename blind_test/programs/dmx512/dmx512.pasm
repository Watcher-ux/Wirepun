; DMX512 packet: break, mark after break, then slots (start 0, 8 bits LSB first, 2 stop bits, a gap). One program, both ways.
; A = desk, B = fixture. A packet ends when the desk's FIFO is empty (the line rests high); the next one needs a new start.
; The fixture hunts for a break with obs=track: every edge restarts the row, so it only samples a level that has stood for P1/2
; (80 us). A low stop bit is no error: it may be the next break, 38 us old by then, so P2/2 (46 us) more of low makes one.
; Desk periods: P0 = bit, P1 = break, P2 = 8 us. Fixture periods: P0 = bit, P1 = 160 us, P2 = 92 us.
.lanes dmx
.bitorder lsb
.period P0 239
.errvec brk

      dmx=1@A ld.A jmp brk
brk:  dmx=0@A sync=dmx:any t=P1 obs=track soft
      jf brk
mab:  dmx=1@A t=P2
      dmx=1@A t=P2 jmp go
idle: dmx=1@A ld.A
go:   ldc c0,8
      dmx=0@A sync=dmx:fall nowdt t=P0 obs=full          ; start bit
bit:  dmx=D@A shift t=P0 obs=track sync=dmx:any jnz c0,bit
      dmx=1@A t=P0 obs=full soft                         ; stop bit 1
      jf late
      dmx=1@A t=P0 obs=half                              ; stop bit 2
      st.A frame
      dmx=1@A t=P2 jmp idle                              ; gap
late: dmx=0@A sync=dmx:any t=P2 obs=track soft           ; fixture only
      jf brk
      jmp mab
