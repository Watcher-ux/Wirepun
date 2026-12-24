; PT2262 encoder, the memory: keeps one byte and gives its bits out again and again, so the host sends the code word once and the
; chip repeats it. Three engines run this program (bytes 0, 1, 2); rc_wave.pasm makes the pulses and asks for bits.
; A shift register loses each bit it sends, so the byte v lives in loop counter c1, as v + 1. One step turns v right by one bit:
;   1. count c1 down to 0. Two counts take one off c0, so c0 = 128 - v/2, and where the count ends (odd or even) says what bit 0 is.
;   2. wait for the request, show bit 0 in this engine's window of time on wire `b` (P1 = delay, differs per engine).
;   3. count c0 down to 0 and c1 with it, from a start value that puts bit 0 back in at the top: c1 = v/2 + 128 * bit 0 + 1.
; A step takes at most 3100 clocks, the wave engine asks every 5600.
; Loading: c1 starts at 256 (0) and each 0 bit takes its weight off. The engines load one after another, `go` passes the turn.
; Entry: `load` for byte 0, `wait1` for byte 1, `wait2` for byte 2. All timed for 4 MHz.
.lanes data rq b go
.bitorder msb
.period P0 349
.period P1 349
.period P2 9
wait2: sync=go:fall by=B nowdt
wait1: sync=go:fall by=B nowdt
load:  b=1@A ld.A ldc c1,0
       b=D@A shift t=P2                          ; weight 1
       b=1@A rb soft t=1 jnf n0                  ; reads back the bit: a 1 needs no subtraction
       jnz c1,n0
n0:       b=D@A shift t=P2                          ; weight 2
       b=1@A rb soft t=1 jnf n1                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,2
s1:       jnz c1,t1
t1:   jnz c0,s1
n1:       b=D@A shift t=P2                          ; weight 4
       b=1@A rb soft t=1 jnf n2                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,4
s2:       jnz c1,t2
t2:   jnz c0,s2
n2:       b=D@A shift t=P2                          ; weight 8
       b=1@A rb soft t=1 jnf n3                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,8
s3:       jnz c1,t3
t3:   jnz c0,s3
n3:       b=D@A shift t=P2                          ; weight 16
       b=1@A rb soft t=1 jnf n4                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,16
s4:       jnz c1,t4
t4:   jnz c0,s4
n4:       b=D@A shift t=P2                          ; weight 32
       b=1@A rb soft t=1 jnf n5                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,32
s5:       jnz c1,t5
t5:   jnz c0,s5
n5:       b=D@A shift t=P2                          ; weight 64
       b=1@A rb soft t=1 jnf n6                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,64
s6:       jnz c1,t6
t6:   jnz c0,s6
n6:       b=D@A shift t=P2                          ; weight 128
       b=1@A rb soft t=1 jnf n7                  ; reads back the bit: a 1 needs no subtraction
       ldc c0,128
s7:       jnz c1,t7
t7:   jnz c0,s7
n7: go=0@A t=P2
       go=1@A
turn:  ldc c0,128
       jmp even
pair:  jnz c0,even
even:  jnz c1,odd
       sync=rq:fall by=B nowdt obs=full t=P1     ; ended after an odd count of v + 1: bit 0 is 0
       b=0@A t=P0
       b=1@A ldc c1,129
       jmp back
odd:   jnz c1,pair
       sync=rq:fall by=B nowdt obs=full t=P1     ; bit 0 is 1: `b` stays high
       b=1@A t=P0
       ldc c1,1
back:  jnz c1,back2
back2: jnz c0,back
       jmp turn
