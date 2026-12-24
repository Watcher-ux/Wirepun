; Modified Miller, card side. Two engines.
; dec (role B): turns the falling edges into bits. The time from one pause to the next is 1, 1.5 or 2 bits, and what it means depends
; on whether the last pause was a Z (a 0) or an X (a 1). A window row (obs=track on the fall) ends at the edge or after P; the next
; row sees from the level which of the two it was. The 0 of a Z is only handed on when another pause follows, so the end bit never is.
; Windows from the last pause: P1 to 1.1 bits, P2 to 1.6, P2 again to 2.1. P0 = one step of the helper wires.
; byt (role MON): takes the bits d on ck, checks the odd parity, stores the byte.
.lanes data d ck
.bitorder lsb
.errvec init
.errvec.MON byt

init: d=0@B ck=0@B by=B
idle: sync=data:fall nowdt                   ; start: Z
      sync=data:fall t=P1 obs=track
      data=1@A soft obs=full
      jf z                                   ; Z again: a 0 is pending
      sync=data:fall t=P2 obs=track
      data=1@A soft obs=full
      jf one
      jmp idle
z:    sync=data:fall t=P1 obs=track          ; last pause was a Z, its 0 not handed on yet
      data=1@A soft obs=full
      jf zero
      sync=data:fall t=P2 obs=track
      data=1@A soft obs=full
      jf zone
      jmp idle                               ; silence: that 0 was the end bit
x:    sync=data:fall t=P1 obs=track          ; last pause was an X
      data=1@A soft obs=full
      jf one
      sync=data:fall t=P2 obs=track
      data=1@A soft obs=full
      jf zero                                ; Y, then Z
      sync=data:fall t=P2 obs=track
      data=1@A soft obs=full
      jf zone                                ; Y, then X
      jmp idle                               ; silence: the end bit was a Y
zero: d=0@B ck=0@B by=B t=P0
      ck=1@B by=B t=P0 jmp z
zone: d=0@B ck=0@B by=B t=P0
      ck=1@B by=B t=P0
one:  d=1@B ck=0@B by=B t=P0
      ck=1@B by=B t=P0 jmp x

byt:  ldc c0,7
      d=D@B shift sync=ck:rise nowdt
bit:  d=D@B shift sync=ck:rise jnz c0,bit
      d=D@B parodd sync=ck:rise
      st.B frame jmp byt
