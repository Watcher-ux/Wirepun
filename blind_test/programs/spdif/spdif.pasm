; S/PDIF, 48 kHz. Transmitter (role A, 55.296 MHz, UI = 9 clocks): rows tx (engine 0) and tail (engine 1). Receiver (role B, 60 MHz): rows rx.
; The host hands over 4 bytes a subframe: the preamble's code in bits 0-3, 24 sample bits, V, U, C and the parity bit (the host's checksum).
; The program makes the three preambles, the biphase-mark code, the last edge and the rest.
; Code without a branch: data is an NRZI lane (line_code 1: a sent 0 = change, 1 = stay). "pareven" with a cleared parity = 0 = the change
; that starts a slot; then the bit goes out on the spare wire h, and "parodd" of that one bit = NOT bit = a change in the middle for a 1.
; A slot is 3 + 6 and 3 + 3 + 3 clocks. ldc and ld.A clear the parity.
; End: the wire rises as for a next preamble; without a next byte ld.A stalls there with e at 0; tail sees that and pulls the wire to 0 for
; good. So one run per start, and the host has to keep the FIFO filled (a byte lasts 144 clocks).
; Transmitter periods: P0 = 1 UI, P1 = 2 UI, P2 = 3 UI. tail: P0/2 = look at e, P1 = the rest of 2 UI.
; Receiver: also an NRZI lane: one sample 0.7 slot after the edge that starts it; same level as at the sample before = 1.
; A rise with the wire still high 2.3 UI later is a preamble. Its 4th UI is taken twice as "changed" = two 0 bits; then "5th UI is low" (M, W)
; and "7th UI is low" (B, W) are the code's bits 1 and 0. In pin mode 2 the rows data=0@B, 1@B drive nothing, they only set the NRZI memory.
; It doesn't check the parity. After the end of a run it waits inside a subframe: one run per start.
; Receiver periods: P0/2 = 0.7 slot, P1/2 = 2.3 UI, P2/2 = 6 clocks: to the middle of the 5th UI.
.lanes data h e
.bitorder lsb
tx:    data=0@A h=1@A e=1@A ldc c0,20
rest:  data=0@A t=P2 jnz c0,rest
pre:   data=1@A e=0@A ld.A                        ; 3 UI high; meanwhile look at the code
       e=1@A h=D@A shift
       h=1@A rb soft jf pm                        ; rb still sees the bit: flag = it is a 0
       h=D@A shift
       h=1@A rb soft jf pb
       h=D@A shift                                ; W
       h=D@A shift
       data=0@A t=P1
       data=1@A t=P0
       data=0@A t=P0 ldc c0,4
       data=0@A t=P0 jmp s0
pb:    h=D@A shift                                ; B
       h=D@A shift
       data=0@A t=P0
       data=1@A t=P0
       data=0@A t=P1 ldc c0,4
       data=0@A t=P0 jmp s0
pm:    h=D@A shift                                ; M
       h=D@A shift
       h=D@A shift t=P0
       data=0@A t=P2
       data=1@A t=P0 ldc c0,4
       data=0@A t=P0 jmp s0
s0:    data=D@A pareven                           ; byte 0: the change that starts the slot
       h=D@A shift jnz c0,x0
       data=D@A parodd                            ; its last bit
       ld.A ldc c0,8
       jmp s1
s1:    data=D@A pareven                           ; byte 1: the change that starts the slot
       h=D@A shift jnz c0,x1
       data=D@A parodd                            ; its last bit
       ld.A ldc c0,8
       jmp s2
s2:    data=D@A pareven                           ; byte 2: the change that starts the slot
       h=D@A shift jnz c0,x2
       data=D@A parodd                            ; its last bit
       ld.A ldc c0,8
       jmp s3
s3:    data=D@A pareven                           ; byte 3: the change that starts the slot
       h=D@A shift jnz c0,x3
       data=D@A parodd                            ; its last bit
       t=1
       jmp pre
x0:    data=D@A parodd
       ldc c1,1
       jmp s0
x1:    data=D@A parodd
       ldc c1,1
       jmp s1
x2:    data=D@A parodd
       ldc c1,1
       jmp s2
x3:    data=D@A parodd
       ldc c1,1
       jmp s3
tail:  e=1@A soft sync=e:fall nowdt obs=half t=P0 jnf tail
       by=B t=P1
       data=0@B by=B halt

rx:    data=1@A soft sync=data:rise nowdt obs=half t=P1 jf rx     ; preamble?
       data=D@A shift sync=data:fall nowdt        ; 4th UI: 0
       data=1@B by=B
       data=D@A shift obs=full                    ; and again
       data=D@A shift obs=half t=P2 ldc c0,3      ; 5th UI
       data=0@B by=B
       data=D@A shift obs=half t=P0               ; 7th UI
       data=0@B by=B
       t=1                                        ; the fall after an M's 7th UI must not be taken for slot 4
       t=1
r0:    data=D@A shift sync=data:any nowdt obs=half t=P0 jnz c0,r0
       data=D@A shift sync=data:any nowdt obs=half t=P0 st.A ldc c0,7
r1:    data=D@A shift sync=data:any nowdt obs=half t=P0 jnz c0,r1
       data=D@A shift sync=data:any nowdt obs=half t=P0 st.A ldc c0,7
r2:    data=D@A shift sync=data:any nowdt obs=half t=P0 jnz c0,r2
       data=D@A shift sync=data:any nowdt obs=half t=P0 st.A ldc c0,7
r3:    data=D@A shift sync=data:any nowdt obs=half t=P0 jnz c0,r3
       data=D@A shift sync=data:any nowdt obs=half t=P0 st.A frame jmp rx
