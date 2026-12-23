; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; Deliberately bad: uart.pasm with 7 data bits instead of 8 on both sides. The two roles
; still agree on the wire (no error), but the byte the receiver stores is not the byte
; the talker loaded. Expected: pair fails at the round-trip check.
.lanes line
.bitorder lsb
.period P0 520
.errvec idle
idle:  line=1@A ld.A ldc c0,7
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
