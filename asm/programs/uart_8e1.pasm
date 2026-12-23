; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; UART 8E1 (even parity), LSB first. Same as uart.pasm plus one parity row: the
; transmitter sends the even-parity bit, the receivers check it on chip (pareven).
; Change pareven to parodd for 8O1. Party A = transmitter, party B = receiver.
; P0 = cycles per bit - 1, as in uart.pasm.
.lanes line
.bitorder lsb
.period P0 520
.errvec idle

idle:  line=1@A ld.A ldc c0,8                 ; A: idle high, wait for a byte (ldc clears parity)
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
par:   line=D@A t=P0 obs=full pareven         ; parity bit, checked by B and MON
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
