; Step/direction interface, both ways.
;
; Talk (12 MHz, all engines role A, one set of pads). The period (13 bits, in us) is kept in the chip and used again for every step:
; the host sends it once, as high part (period >> 5) and low part (5 bits). A shift register loses its bits, so both live in a loop
; counter: counting c1 down takes a time that depends on it and leaves its complement in c0, counting c0 down puts it back.
;   steps (engine 0)  makes step and dir, c1 = steps left. After a step it waits for two falls of helper `a`, then a fixed 1.9 ms.
;   high  (engine 1)  from the step on counts (high part - 60) x 32 us, then pulls `a`. P0 = 32 us less 6 clocks.
;   low   (engine 2)  from that fall on counts (low part + 1) x 1 us, then pulls `a`. P0 = 6 clocks: a pass takes 12.
; Both put their count back during the fixed 1.9 ms. Helper h carries bits that the program branches on (while loading, before the move).
; Loading: c1 starts at 255 + offset, each 0 bit takes its weight off. The three engines load one after the other, low, high, steps;
; `a` is 0 while low loads, which tells the two users of the same rows apart (the flag then stays as it is).
.lanes step dir a h
.bitorder lsb
      step=0@A dir=0@A a=0@A h=1@A t=P2
      a=1@A t=P2
      ld.A ldc c1,255
      h=D@A shift
      h=1@A rb soft jnf s1
      jnz c1,s1
s1:   h=D@A shift
      h=1@A rb soft jnf s2
      ldc c0,2
s1x:  jnz c1,s1y
s1y:  jnz c0,s1x
s2:   h=D@A shift
      h=1@A rb soft jnf s3
      ldc c0,4
s2x:  jnz c1,s2y
s2y:  jnz c0,s2x
s3:   h=D@A shift
      h=1@A rb soft jnf s4
      ldc c0,8
s3x:  jnz c1,s3y
s3y:  jnz c0,s3x
s4:   h=D@A shift
      h=1@A rb soft jnf s5
      ldc c0,16
s4x:  jnz c1,s4y
s4y:  jnz c0,s4x
s5:   h=D@A shift
      h=1@A rb soft jnf s6
      ldc c0,32
s5x:  jnz c1,s5y
s5y:  jnz c0,s5x
s6:   h=D@A shift
      h=1@A rb soft jnf s7
      ldc c0,64
s6x:  jnz c1,s6y
s6y:  jnz c0,s6x
s7:   h=D@A shift
      h=1@A rb soft jnf s8
      ldc c0,128
s7x:  jnz c1,s7y
s7y:  jnz c0,s7x
s8:   ld.A
      dir=D@A t=P2
st:   step=1@A t=P0
      step=0@A jnz c1,more
      frame halt
more: sync=a:fall by=B nowdt
      sync=a:fall by=B nowdt
      t=P1 jmp st

high: h=1@A t=P1                                 ; high part, less 60
      ldc c1,195
      jmp ld
low:  h=1@A ldc c1,0                             ; low part, plus 1
ld:   ld.A
      h=D@A shift
      h=1@A rb soft jnf n1
      jnz c1,n1
n1:   h=D@A shift
      h=1@A rb soft jnf n2
      ldc c0,2
n1x:  jnz c1,n1y
n1y:  jnz c0,n1x
n2:   h=D@A shift
      h=1@A rb soft jnf n3
      ldc c0,4
n2x:  jnz c1,n2y
n2y:  jnz c0,n2x
n3:   h=D@A shift
      h=1@A rb soft jnf n4
      ldc c0,8
n3x:  jnz c1,n3y
n3y:  jnz c0,n3x
n4:   h=D@A shift
      h=1@A rb soft jnf n5
      ldc c0,16
n4x:  jnz c1,n4y
n4y:  jnz c0,n4x
n5:   h=D@A shift
      h=1@A rb soft jnf n6
      ldc c0,32
n5x:  jnz c1,n5y
n5y:  jnz c0,n5x
n6:   h=D@A shift
      h=1@A rb soft jnf n7
      ldc c0,64
n6x:  jnz c1,n6y
n6y:  jnz c0,n6x
n7:   h=D@A shift
      h=1@A rb soft jnf n8
      ldc c0,128
n7x:  jnz c1,n7y
n7y:  jnz c0,n7x
n8:   a=1@B soft obs=full ldc c0,0               ; flag = this is `low`
run:  sync=step:rise by=B nowdt jnf cnt
      sync=a:fall by=B nowdt
cnt:  jnz c0,cnt1
cnt1: jnz c1,cnt t=P0
      a=0@A ldc c1,0
      a=1@A
back: jnz c1,bk1
bk1:  jnz c0,back
      jmp run

; Listen (4 MHz, role B). watch (engine 1) turns `a` over at every step (a is an NRZI lane, D = 0 = change; an edge starts the track
; row again, drives included). When no step comes for P0 = 12 ms it pulls h low and turns `a` over once more.
; count (engine 0) counts c1 down at every change of `a`. dir is taken at the first step.
watch: a=1@B h=1@B by=B
wt:   sync=step:rise nowdt
      a=D@B sync=step:rise obs=track t=P0
      h=0@B by=B
      a=D@B by=B t=P1
      h=1@B by=B jmp wt

count: ldc c1,0
      dir=D@A shift sync=a:any nowdt jnz c1,cw
cw:   h=1@A soft sync=a:any nowdt jf done
      jnz c1,cw
done: ldc c0,7                                   ; seven 0s from h, then the byte is 0 or 1
dz:   h=D@A shift obs=full jnz c0,dz
      st.A
      sync=h:rise nowdt
; The number of steps as a byte, LSB first: each pass halves one counter into the other, and where the count ends gives the bit.
; Even passes start from 256 - q and leave q/2 + 1, odd ones start from q + 1 and leave 256 - q/2.
      ldc c0,129                                 ; bit 0
b0x:  jnz c0,b0y
b0y:  jnz c1,b0z
      h=1@B by=B jmp b0w
b0z:  jnz c1,b0x
      h=0@B by=B
b0w:  h=D@A shift obs=full
      ldc c1,1
b1x:  jnz c1,b1y
b1y:  jnz c0,b1z
      h=0@B by=B jmp b1w
b1z:  jnz c0,b1x
      h=1@B by=B
b1w:  h=D@A shift obs=full
      ldc c0,129
b2x:  jnz c0,b2y
b2y:  jnz c1,b2z
      h=1@B by=B jmp b2w
b2z:  jnz c1,b2x
      h=0@B by=B
b2w:  h=D@A shift obs=full
      ldc c1,1
b3x:  jnz c1,b3y
b3y:  jnz c0,b3z
      h=0@B by=B jmp b3w
b3z:  jnz c0,b3x
      h=1@B by=B
b3w:  h=D@A shift obs=full
      ldc c0,129
b4x:  jnz c0,b4y
b4y:  jnz c1,b4z
      h=1@B by=B jmp b4w
b4z:  jnz c1,b4x
      h=0@B by=B
b4w:  h=D@A shift obs=full
      ldc c1,1
b5x:  jnz c1,b5y
b5y:  jnz c0,b5z
      h=0@B by=B jmp b5w
b5z:  jnz c0,b5x
      h=1@B by=B
b5w:  h=D@A shift obs=full
      ldc c0,129
b6x:  jnz c0,b6y
b6y:  jnz c1,b6z
      h=1@B by=B jmp b6w
b6z:  jnz c1,b6x
      h=0@B by=B
b6w:  h=D@A shift obs=full
      ldc c1,1
b7x:  jnz c1,b7y
b7y:  jnz c0,b7z
      h=0@B by=B jmp b7w
b7z:  jnz c0,b7x
      h=1@B by=B
b7w:  h=D@A shift obs=full
      st.A
      h=1@B by=B frame jmp count
