; USB Power Delivery on the CC wire, 300 kbit/s, 60 MHz (a bit = 200 clocks). One file; the program makes preamble, SOP, 4b5b, BMC and EOP.
; Sending a frame: engines 0 and 3 (code, turn) make the bits, 4b5b included, on helper q, a byte each in turn, because a frame can be
; longer than one FIFO; engine 1 (bmc) turns them into BMC on cc.
; Listening: engine 2 (dec) finds the frame and undoes BMC and 4b5b, engine 3 (byt) collects the bytes; engines 0, 1 and 3 then send the
; GoodCRC that the host has put in the FIFOs (dec doesn't check the CRC: that is the host's). One frame per start of the engines.
; Line code: cc is an NRZI lane (register 15), "D pareven" with a cleared parity sends a 0 = the level changes.
.lanes cc q e k
.bitorder lsb

; ---- code. P0 = 167 clocks, P1 = a bit, P2 = 1809 clocks, the other engine's byte
reply: sync=k:fall by=B nowdt
      t=P2                                   ; 60 us before the answer
      t=P2
code: q=0@A e=1@A ld.A ldc c0,32
      q=0@A e=0@A ldc c1,3                   ; the fall of e starts bmc
pre:  q=0@A e=1@A t=P1
      q=1@A t=P1 jnz c0,pre
sy:   q=0@A t=P1                             ; Sync-1 three times
      q=0@A t=P1
      q=0@A t=P1
      q=1@A t=P1
      q=1@A t=P1 jnz c1,sy
      q=1@A t=P1                             ; Sync-2
      q=0@A t=P1
      q=0@A t=P1
      q=0@A t=P1
      q=1@A t=P1 ldc c0,2
; A nibble. Its first code bit is its bit 0; the other four depend on bits 1 to 3, and for 0 and 1 also on bit 0.
; e carries each bit for a moment, so that the program can branch on it (rb sees the old level; flag = bit was 0).
nib:  q=D@A shift t=P0
      e=D@A shift
      e=1@A rb soft jf x0
      e=D@A shift
      e=1@A rb soft jf x10
      e=D@A shift
      e=1@A rb soft jf n67
      jf nEF                                 ; 6 clocks, wherever it goes
nEF:  q=0@A t=P1 jmp s111
n67:  jf m67
m67:  q=1@A t=P1 jmp s110
x10:  e=D@A shift
      e=1@A rb soft jf n23
      jf nAB
nAB:  q=1@A t=P1 jmp s101
n23:  jf m23
m23:  q=0@A t=P1 jmp s101
x0:   e=D@A shift
      e=1@A rb soft jf x00
      e=D@A shift
      e=1@A rb soft jf n45
      jf nCD
nCD:  q=1@A t=P1 jmp s011
n45:  jf m45
m45:  q=1@A t=P1 jmp s010
x00:  e=D@A shift
      e=1@A rb soft jf n01
      jf n89
n89:  q=1@A t=P1 jmp s001
n01:  q=1@A rb soft jf n0                    ; q still shows bit 0
      q=0@A t=P1 jmp s010
n0:   q=1@A t=P1
s111: q=1@A t=P1                             ; code bits 2 and 3, then 4
      q=1@A t=P1 jmp one
s110: q=1@A t=P1
      q=1@A t=P1 jmp zero
s101: q=1@A t=P1
      q=0@A t=P1 jmp one
s011: q=0@A t=P1
      q=1@A t=P1 jmp one
s010: q=0@A t=P1
      q=1@A t=P1 jmp zero
s001: q=0@A t=P1
      q=0@A t=P1 jmp one
one:  q=1@A jmp last
zero: q=0@A
last: jnz c0,half
      ldc c1,7
w3:   jnz c1,w3
      t=P0
      q=1@A t=P2                             ; the other engine's byte
more: e=0@A ld.A ldc c0,2                    ; no more bytes: stalls with e = 0, and bmc ends the frame after this bit
      e=1@A ldc c1,6
w1:   jnz c1,w1
      t=P0 jmp nib
half: ldc c1,7
w2:   jnz c1,w2
      t=P0 jmp nib
turn: sync=e:fall by=B nowdt ldc c0,10       ; second engine: starts here and is due after preamble, SOP and one byte
tw:   t=P2 jnz c0,tw
      t=P1
      t=P1 ldc c1,38
tx:   jnz c1,tx
      q=1@A jmp more

; ---- bmc. P0 = 94 clocks, P2 = half a bit. k is a copy of cc: at the end the program must know the level
answ: sync=k:fall by=B nowdt
bmc:  sync=e:fall by=B nowdt
      cc=1@A k=1@A ldc c0,1
bit:  cc=D@A k=D@A pareven q=1@B soft t=P0
      jf bit0
      cc=D@A k=D@A pareven t=P0
next: e=1@B soft jnf bit
      cc=D@A k=D@A pareven t=P2              ; EOP 1 0 1 1 0
      cc=D@A k=D@A pareven t=P2
      cc=D@A k=D@A pareven t=P2
      t=P2
      cc=D@A k=D@A pareven t=P2
      cc=D@A k=D@A pareven t=P2
      cc=D@A k=D@A pareven t=P2
      cc=D@A k=D@A pareven t=P2
      cc=D@A k=D@A pareven t=P2
      t=P2
      cc=D@A k=D@A pareven t=P2              ; the last change
      k=1@A rb soft jf low
      t=P2                                   ; it went high: one bit of that, then low
      cc=0@A t=P2
low:  cc=1@B soft halt
bit0: t=P0 jmp next

; ---- dec, role B. A bit starts at an edge; P0/2 later the level has changed (1) or not (0). NRZI view: flag = unchanged = 0.
; P1 (first), P2 = steps of the helper wires: q = data, e = clock, both edges.
dec:  q=1@B e=1@B k=1@B by=B
hunt: cc=D@A sync=cc:any nowdt               ; two 0s in a row: only in the first Sync-1
      cc=D@A pareven soft t=P0 obs=half
      jnf hunt
      cc=D@A sync=cc:any nowdt
      cc=D@A pareven soft t=P0 obs=half
      jnf hunt
      ldc c0,18                              ; the rest of the SOP
sop:  sync=cc:any nowdt
      t=P0 obs=half jnz c0,sop
sym:  cc=D@A sync=cc:any nowdt               ; code bit 0 = nibble bit 0: on q, clocked later
      cc=D@A pareven soft t=P0 obs=half
      jf b0
      q=1@B by=B jmp c1
b0:   q=0@B by=B
c1:   cc=D@A sync=cc:any nowdt
      cc=D@A pareven soft t=P0 obs=half
      jf y0
      cc=D@A sync=cc:any nowdt               ; 1
      cc=D@A pareven soft t=P0 obs=half
      jf y10
      cc=D@A sync=cc:any nowdt               ; 11
      cc=D@A pareven soft t=P0 obs=half
      jf y110
      cc=D@A sync=cc:any nowdt               ; 111
      cc=D@A pareven soft t=P0 obs=half
      jnf o000                               ; 1111 = 0
      e=0@B by=B t=P1                        ; 1110 = 6, 7
      q=1@B e=1@B by=B t=P2
      q=1@B e=0@B by=B t=P2
      q=0@B e=1@B by=B jmp sym
y110: sync=cc:any nowdt                      ; 110 = A, B
      t=P0 obs=half
      e=0@B by=B t=P1
      q=1@B e=1@B by=B t=P2
      q=0@B e=0@B by=B t=P2
      q=1@B e=1@B by=B jmp sym
y10:  cc=D@A sync=cc:any nowdt               ; 10
      cc=D@A pareven soft t=P0 obs=half
      jf y100
      cc=D@A sync=cc:any nowdt               ; 101
      cc=D@A pareven soft t=P0 obs=half
      jf y1010
      e=0@B by=B t=P1                        ; 1011 = C, D
      q=0@B e=1@B by=B t=P2
      q=1@B e=0@B by=B t=P2
      q=1@B e=1@B by=B jmp sym
y1010: e=0@B by=B t=P1                       ; 1010 = 4, 5
      q=0@B e=1@B by=B t=P2
      q=1@B e=0@B by=B t=P2
      q=0@B e=1@B by=B jmp sym
y100: sync=cc:any nowdt                      ; 100 = 8, 9
      t=P0 obs=half
      e=0@B by=B t=P1
      q=0@B e=1@B by=B t=P2
      q=0@B e=0@B by=B t=P2
      q=1@B e=1@B by=B jmp sym
y0:   cc=D@A sync=cc:any nowdt               ; 0
      cc=D@A pareven soft t=P0 obs=half
      jf y00
      cc=D@A sync=cc:any nowdt               ; 01
      cc=D@A pareven soft t=P0 obs=half
      jf y010
      cc=D@A sync=cc:any nowdt               ; 011
      cc=D@A pareven soft t=P0 obs=half
      jf eop
      e=0@B by=B t=P1                        ; 0111 = E, F
      q=1@B e=1@B by=B t=P2
      q=1@B e=0@B by=B t=P2
      q=1@B e=1@B by=B jmp sym
y010: sync=cc:any nowdt                      ; 010 = 2, 3
      t=P0 obs=half
      e=0@B by=B t=P1
      q=1@B e=1@B by=B t=P2
      q=0@B e=0@B by=B t=P2
      q=0@B e=1@B by=B jmp sym
y00:  sync=cc:any nowdt                      ; 00 = 1
      t=P0 obs=half
      sync=cc:any nowdt
      t=P0 obs=half
o000: e=0@B by=B t=P1
      q=0@B e=1@B by=B t=P2
      q=0@B e=0@B by=B t=P2
      q=0@B e=1@B by=B jmp sym
eop:  q=1@B e=0@B k=0@B by=B t=P1            ; 0110: frame over, let the other engines answer
      e=1@B k=1@B by=B halt

; ---- byt, role A. Bits q on both edges of e. k = 0 with an edge: the frame is over; this engine then helps to send the answer
byt:  q=D@B shift sync=e:any by=B nowdt
      k=1@B soft jf turn
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      q=D@B shift sync=e:any by=B nowdt
      st.B frame jmp byt
