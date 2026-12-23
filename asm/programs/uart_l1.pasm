; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; UART 8N1 on lane 1: uart.pasm with the line on the engine's second lane, so two UART
; engines can share one pad nibble (a lane offset does the same with uart.pasm itself). Used by the
; full-duplex interposer: one engine talks on lane 0 of a nibble, another on lane 1.
; Roles and P0 as in uart.pasm.
.lanes spare line
.bitorder lsb
.period P0 520
.errvec idle

idle:  line=1@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
