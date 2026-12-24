; SWIM, target side (the STM8). Two engines on one open-drain wire. In a frame A = who sends it, B = who answers it.
; Engine 1 (role B, entry first) takes the host's frames, header 0, and acknowledges them: first the command (3 bits), then bytes.
; It pulses the helper wire rxd with each answer.
; Engine 0 (role A) sends the data of a read, header 1. It counts the 5 frames of a command on rxd and then sends whatever its own
; host has given it; in a write that is nothing, so it stays quiet. busy = 0 tells engine 1 that a frame is our own.
; One command per start of the engines. A wrong parity raises an error and gets no answer (a real STM8 answers 0).
.lanes swim busy rxd
.opendrain swim
.bitorder msb
.errvec.A dead
.errvec.B next

      swim=1@A busy=1@A ldc c0,5
cnt:  rxd=0@B by=B sync=rxd:fall nowdt jnz c0,cnt
      t=P2
gap:  swim=1@A busy=1@A ld.A t=P0            ; a write stays here for good
      busy=0@A ldc c0,5
g:    t=P0 jnz c0,g
      ldc c0,8
      swim=0@A t=P0                          ; header: 1
      swim=1@A t=P1
      swim=1@A t=P0
sb:   swim=0@A t=P0                          ; every bit: 250 ns low, 2250 ns of D, 250 ns let go
      swim=D@A shift t=P1
      swim=1@A t=P0 jnz c0,sb
      swim=0@A t=P0                          ; parity
      swim=D@A pareven t=P1
      swim=1@A
      swim=1@B by=B sync=swim:fall nowdt t=P2 obs=full ; the other side's answer must be a 1
      jmp gap
dead: swim=1@A busy=1@A halt

first: ldc c0,3
      jmp wait
next: ldc c0,8
wait: busy=1@A soft sync=swim:fall nowdt     ; a header's fall, unless our own sender is at work
      jf wait
      swim=0@A t=P1 obs=half                 ; header
rb:   swim=D@A shift sync=swim:fall t=P1 obs=half jnz c0,rb
      swim=D@A pareven sync=swim:fall t=P1 obs=half
      st.A frame
      swim=1@B by=B t=P2
      swim=0@B rxd=0@B by=B t=P0             ; the answer, a 1
      swim=1@B rxd=1@B by=B t=P0 jmp next
