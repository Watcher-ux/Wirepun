; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; Deliberately bad: the receiver waits for the line to rise after the stop bit, but the
; line is already high, so it waits forever and never stores the byte (nowdt: no
; watchdog either). Expected: pair fails at the no-stall check.
.lanes line
.bitorder lsb
.period P0 520
.errvec idle
idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
stop:  line=1@A sync=line:rise nowdt t=P0 obs=half
       st.A frame jmp idle
