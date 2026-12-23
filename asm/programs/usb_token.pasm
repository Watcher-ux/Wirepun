; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; USB low-speed token packet (IN, OUT, SETUP) with bit stuffing and CRC5 done by the engine
; : SYNC, PID, 7 address bits and 4 endpoint bits (11 bits, LSB first), CRC5, EOP.
; Engine register 15 = 0x13: NRZI lanes 0 and 1, bit 4 bit stuffing, bit 5 clear = CRC5.
;   Party A = sender: TX FIFO holds 0x80 (SYNC), PID, addr | endp[0] << 7, endp >> 1.
;   Party B = receiver, MON = checker: RX FIFO gets PID, the first 8 token bits, then the
;   last 3 token bits in bits 7:5 of the third byte (the shift register keeps going: the
;   low 5 bits are left over from the byte before). The CRC5 is checked on chip at EOP.
; Same row layout as usb_ls.pasm; only the token length and CRC width differ.
; prove: reg15=0x13 inv=2 bytes_a=4 fix_a=0:0x80 b_from=1 check_b=2 p0=4 depth=480
.lanes dp dm
.bitorder lsb
.period P0 39
.errvec init

init:  dp=1@A dm=1@A t=P0 ld.A ldc c0,6                         ; idle J; A loads SYNC
s0:    dp=D@A dm=D@A shift sync=dp:fall nowdt t=P0 obs=full     ; SYNC bit 1 (J to K)
s1:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any jnz c0,s1
s8:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any ld.A ldc c0,7      ; A loads PID
p1:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any jnz c0,p1
p8:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any ld.A ldc c0,7 sta crcclr  ; store PID; CRC from here
t01:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any jnz c0,t01
t08:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any ld.A ldc c0,2 sta     ; 8 token bits; store
t11:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any jnz c0,t11
t13:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any ldc c0,5 sta          ; 11th bit; store
c:     dp=D@A dm=D@A crcout t=P0 obs=track sync=dp:any jnz c0,c                 ; 5 CRC bits
eop1:  dp=0@A dm=1@A t=P0 obs=full crcchk frame                ; SE0; listeners check the CRC
eop2:  dp=0@A dm=1@A t=P0 obs=full                             ; SE0
eopj:  dp=1@A dm=1@A t=P0 obs=full jmp init                    ; J
