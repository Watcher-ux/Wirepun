; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; Deliberately bad (formal/prove_program.py must FAIL it): uart.pasm, but the talker also
; pulls lane 1 low while idle, a lane the program never declared (.lanes names only
; `line`). Expected: free and pair fail at the declared-lanes check.
.lanes line
.bitorder lsb
.period P0 520
.errvec idle
idle:  line=1@A L1=0@A ld.A ldc c0,8
start: line=0@A sync=line:fall nowdt t=P0 obs=full
bit:   line=D@A shift t=P0 obs=track sync=line:any jnz c0,bit
stop:  line=1@A t=P0 obs=half st.A frame jmp idle
