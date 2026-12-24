; SWIM, host side (debugger). Two engines on one open-drain wire. In a frame A = who sends it, B = who answers it.
; Engine 0 (role A) sends the host's frames, header 0: the first byte is the command (3 bits, at the top of the byte), all others
; have 8. After a frame it waits for the target's answer. A 0 as answer raises an error and stops it.
; Engine 1 (role B, entry next) takes the target's data frames in a read, header 1, and acknowledges them. It never needs to know
; whether the command was a read: it takes any frame that starts while engine 0 is not sending (helper wire busy = 1).
; One command per start of the engines, as only the first byte is taken as a command.
; Engine 0: P0 = 250 ns, P1 = 2250 ns, P2/2 = where a bit is read. Engine 1: P0 = 250 ns, P1/2 = where a bit is read, P2 = wait
; before the answer.
.lanes swim busy rxd
.opendrain swim
.bitorder msb
.errvec.A dead
.errvec.B next

      swim=1@A busy=1@A ld.A
      ldc c0,3 
      jmp send
more: swim=1@A busy=1@A t=P0
      ld.A t=P0
      ldc c0,8
send: busy=0@A t=P0
      swim=0@A t=P0                          ; header: 0
      swim=0@A t=P1
      swim=1@A t=P0
sb:   swim=0@A t=P0                          ; every bit: 250 ns low, 2250 ns of D, 250 ns let go
      swim=D@A shift t=P1
      swim=1@A t=P0 jnz c0,sb
      swim=0@A t=P0                          ; parity
      swim=D@A pareven t=P1
      swim=1@A
      swim=1@B by=B sync=swim:fall nowdt t=P2 obs=full ; the other side's answer must be a 1
      jmp more
dead: swim=1@A busy=1@A halt

next: ldc c0,8
wait: busy=1@A soft sync=swim:fall nowdt     ; a header's fall, unless our own sender is at work
      jf wait
      swim=1@A t=P1 obs=half                 ; header
rb:   swim=D@A shift sync=swim:fall t=P1 obs=half jnz c0,rb
      swim=D@A pareven sync=swim:fall t=P1 obs=half
      st.A frame
      swim=1@B by=B t=P2
      swim=0@B rxd=0@B by=B t=P0             ; the answer, a 1
      swim=1@B rxd=1@B by=B t=P0 jmp next
