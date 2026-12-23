; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; USB-shaped packet on a differential pair.
; dp and dm both carry the same NRZI-coded data (set both lanes in the engine's
; NRZI mask); dm also has its polarity bit set, so the pair is
; differential with no extra rows. Constants are raw line states:
;   J = dp 1, dm 1 (dm pin low)    K = dp 0, dm 0 (dm pin high)
;   SE0 = dp 0, dm 1 (both pins low)
; Packet: K (start), 3 bytes NRZI LSB first, SE0 SE0 J (end of packet).
; Party A = sender (host or device), B = receiver, MON = checker. The receiver
; re-centres on every edge (obs=track), which NRZI data needs.
; No bit stuffing here: usb_ls.pasm and usb_token.pasm have it.
; prove: reg15=0x03 inv=2 bytes_a=3 p0=4 depth=420
.lanes dp dm
.bitorder lsb
.period P0 100
.errvec init

init:  dp=1@A dm=1@A t=P0 ld.A ldc c1,3                     ; idle J (one bit at least), first byte
sop:   dp=0@A dm=0@A sync=dp:fall nowdt t=P0 obs=full       ; K: start of packet
nb:    ldc c0,8
bit:   dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any jnz c0,bit
g:     st.A frame jnz c1,more
eop1:  dp=0@A dm=1@A t=P0 obs=full                          ; SE0
eop2:  dp=0@A dm=1@A t=P0 obs=full                          ; SE0
eopj:  dp=1@A dm=1@A t=P0 obs=full jmp init                 ; J
more:  ld.A jmp nb
