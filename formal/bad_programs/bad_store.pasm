; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; Deliberately bad: the receiver stores after every bit, eight bytes per frame, so a host
; that empties its RX FIFO once per transfer would see it overrun after two frames.
; Expected: pair fails (more bytes stored than were sent).
.lanes line
.bitorder lsb
.period P0 520
.errvec idle
idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any st.A jnz c0,bit
stop:  line=1@A t=P0 obs=half frame jmp idle
