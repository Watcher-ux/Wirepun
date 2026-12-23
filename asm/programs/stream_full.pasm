; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; Same as stream.pasm but with fixed-timing listener rows (no obs=track). Continuous NRZ stream (no start/stop per byte): one falling edge starts the
; frame, then bytes follow back to back, MSB first, with a 1-row gap between
; bytes. A listener has nothing to re-align on except the data edges, so this
; is where per-edge re-centring (obs=track) pays off.
; Party A = sender, B = receiver, MON = checker.
; prove: bytes_a=2 tail=1
.lanes line
.bitorder msb
.period P0 520
.errvec init

init:  line=1@A ld.A ldc c0,8
sof:   line=0@A sync=line:fall nowdt t=P0 obs=full      ; frame start bit
bit:   line=D@A shift t=P0 obs=full jnz c0,bit
g1:    ld.A ldc c0,8                                     ; next byte
g2:    st.A frame jmp bit
