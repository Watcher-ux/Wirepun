; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; USB low-speed packet with bit stuffing and CRC16 done by the engine:
; SYNC, PID, two data bytes, CRC16, EOP on a differential pair. dp and dm are both NRZI
; lanes and dm has its polarity bit set, as in usb_nrzi.pasm. Engine register 15 =
; 0x33: NRZI lanes 0 and 1, bit 4 bit stuffing, bit 5 CRC16.
;   Party A = sender: TX FIFO holds 0x80 (SYNC), PID, data 0, data 1.
;   Party B = receiver, MON = checker: RX FIFO gets PID, data 0, data 1; the CRC16 is
;   checked on chip at EOP (crcchk), so a damaged packet raises an error.
; Every row is one bit time (P0 + 1), byte boundaries included: the last
; bit of each byte also loads the next byte (ld.A), stores the finished one for the
; listeners (sta) and reloads the bit counter, so the bit stream has no gaps. After six
; data 1s the engine inserts the stuffed 0 itself, on both sides, and the CRC covers
; the bits between PID and EOP (crc), then is sent (crcout) and checked (crcchk).
; Low speed: 1.5 Mbit/s = 40 clocks a bit at 60 MHz, P0 = 39.
; prove: reg15=0x33 inv=2 bytes_a=4 fix_a=0:0x80 b_from=1 p0=4 depth=380
.lanes dp dm
.bitorder lsb
.period P0 39
.errvec init

init:  dp=1@A dm=1@A t=P0 ld.A ldc c0,6                         ; idle J; A loads SYNC
s0:    dp=D@A dm=D@A shift sync=dp:fall nowdt t=P0 obs=full     ; SYNC bit 1 (J to K): listeners start
s1:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any jnz c0,s1
s8:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any ld.A ldc c0,7      ; A loads PID
p1:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any jnz c0,p1
p8:    dp=D@A dm=D@A shift t=P0 obs=track sync=dp:any ld.A ldc c0,7 sta crcclr  ; store PID; CRC from here
d01:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any jnz c0,d01
d08:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any ld.A ldc c0,7 sta     ; store data 0
d11:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any jnz c0,d11
d18:   dp=D@A dm=D@A shift crc t=P0 obs=track sync=dp:any ldc c0,16 sta         ; store data 1
c:     dp=D@A dm=D@A crcout t=P0 obs=track sync=dp:any jnz c0,c                 ; 16 CRC bits
eop1:  dp=0@A dm=1@A t=P0 obs=full crcchk frame                ; SE0; listeners check the CRC
eop2:  dp=0@A dm=1@A t=P0 obs=full                             ; SE0
eopj:  dp=1@A dm=1@A t=P0 obs=full jmp init                    ; J
