; USB low speed, the host's side of a whole request. 60 MHz, P0 = 39: a bit is 40 clocks. Role A. The host hands over the message's bytes: tokens to
; engine 0, setup bytes and written data to engine 1. The program makes SYNC, the PIDs of DATA and ACK, NRZI, stuffing, CRC16, the packets' ends, whose turn it
; is, and the length of the written data, which it reads in the setup bytes it sends. SYNC and PID are written as levels, the bytes after them go through
; the chip's line code (line_code 51: NRZI on both lanes, stuffing, CRC16; as in usb_ls.pasm). No PID can take part in a run of six 1s with what follows here.
;   tok   (engine 0)  sends a token. After IN it waits for the device's packet and sends the ACK; after SETUP and OUT it waits for DATA and the device's ACK.
;                     Then the next token; none left: it stands there with the wires let go.
;   dat   (engine 1)  the DATA packets. After the first token DATA0 with 8 setup bytes. On the way it looks at the request's direction (bit 7 of byte 0) and
;                     at the length (byte 6, up to 8). Reading: after 5 more packets the empty DATA1. Writing: after 2 more packets DATA1 with that many bytes.
;                     No byte for it (interrupt transfer, request with no data): it stands at ld.A.
;   low   (engine 2)  holds k at 0, so that the others can branch on a bit they send (k=D rb soft: mismatch = 1).
; P1 = 24 (the wait before a packet), P2 = 400 (rest at the start).
; m = D-, p = D+ (inv 2: D+ turned round, so J = 1 1, K = 0 0, SE0 = 0 1). A packet's end is seen as SE0; times count from the rise of D- after it.
.lanes m p k x
.bitorder lsb
.period P0 39
.errvec tok
tok:   m=1@A p=1@A t=P2                             ; J at rest
next:  m=1@B p=1@B soft ld.A t=1
       t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A k=D@A shift rb soft t=P0 jnf out            ; bit 3: IN 1, SETUP 1, OUT 0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A k=D@A shift rb soft t=P0 jnf set            ; bit 6: IN 1, SETUP 0
       m=D@A p=D@A shift t=P0 ld.A ldc c0,7
ia:    m=D@A p=D@A shift t=P0 jnz c0,ia
       m=D@A p=D@A shift t=P0 ld.A ldc c0,7
ib:    m=D@A p=D@A shift t=P0 jnz c0,ib
       m=D@A p=D@A shift t=P0
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       m=1@B p=1@B soft t=1
iw: m=0@B p=1@B soft obs=full t=1 jf iw
       sync=m:rise by=B nowdt
       t=P0
       t=P0
       t=P1
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0
       m=1@A p=1@A t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       t=P0
       m=0@A p=0@A t=P0
       t=P0
       t=P0
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       m=1@B p=1@B soft t=P0 jmp next

out:   m=D@A p=D@A shift t=P0
       m=D@A p=D@A shift t=P0
       m=D@A p=D@A shift t=P0
set:   m=D@A p=D@A shift t=P0 ld.A ldc c0,7
oa:    m=D@A p=D@A shift t=P0 jnz c0,oa
       m=D@A p=D@A shift t=P0 ld.A ldc c0,7
ob:    m=D@A p=D@A shift t=P0 jnz c0,ob
       m=D@A p=D@A shift t=P0
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       m=1@B p=1@B soft t=1
       ldc c1,2 t=1
ow: m=0@B p=1@B soft obs=full t=1 jf ow
       sync=m:rise by=B nowdt
       jnz c1,ow
       t=P1 jmp next

dat:   m=1@B p=1@B soft ld.A t=1
da: m=0@B p=1@B soft obs=full t=1 jf da
       sync=m:rise by=B nowdt
       t=P1
       t=P0
       t=P0 ldc c1,5
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0
       t=P0
       t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0 ldc c0,7
       t=P0 crcclr
b0:    m=D@A p=D@A shift crc t=P0 jnz c0,b0
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 ld.A jf rd     ; bit 7: 1 = the device sends the data
wa:    m=D@A p=D@A shift crc t=P0 ldc c0,6                  ; writing: bytes 1 to 5
wb:    m=D@A p=D@A shift crc t=P0 jnz c0,wb
       m=D@A p=D@A shift crc t=P0 ld.A jnz c1,wa
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t1          ; byte 6: a tree over bits 0 to 2, bit 3 = 8
t0:    m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t01
t00:   m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t001
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,0
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t001:  m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,4
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t01:   m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t011
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,2
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t011:  m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,6
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t1:    m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t11
t10:   m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t101
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,1
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t101:  m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,5
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t11:   m=D@A p=D@A k=D@A shift crc rb soft t=P0 jf t111
       m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,3
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
t111:  m=D@A p=D@A k=D@A shift crc rb soft t=P0 ldc c1,7
       m=D@A p=D@A shift crc t=P0 jf eight
       m=D@A p=D@A shift crc t=P0 jmp b6
eight: m=D@A p=D@A shift crc t=P0 ldc c1,8
b6:    m=D@A p=D@A shift crc t=P0
       m=D@A p=D@A shift crc t=P0 ld.A ldc c0,7
wc:    m=D@A p=D@A shift crc t=P0 jnz c0,wc              ; byte 7
       m=D@A p=D@A shift crc t=P0 ldc c0,16
wd:    m=D@A p=D@A crcout t=P0 jnz c0,wd
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       m=1@B p=1@B soft ld.A t=1                      ; the first byte to write
wf: m=0@B p=1@B soft obs=full t=1 jf wf
       sync=m:rise by=B nowdt
wg: m=0@B p=1@B soft obs=full t=1 jf wg
       sync=m:rise by=B nowdt
       t=P1
       t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0
       t=P0
       t=P0
       m=1@A p=1@A t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       t=P0 ldc c0,6
       m=0@A p=0@A t=P0 crcclr jmp lp
more:  m=D@A p=D@A shift crc t=P0 ld.A ldc c0,6
lp:    m=D@A p=D@A shift crc t=P0 jnz c0,lp
       m=D@A p=D@A shift crc t=P0 jnz c1,more
       m=D@A p=D@A shift crc t=P0 ldc c0,16
wh:    m=D@A p=D@A crcout t=P0 jnz c0,wh
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       jmp dat t=1

rd:    m=D@A p=D@A shift crc t=P0 ldc c0,6                  ; reading: bytes 1 to 5
ra:    m=D@A p=D@A shift crc t=P0 jnz c0,ra
       m=D@A p=D@A shift crc t=P0 ld.A jnz c1,rd
       m=D@A p=D@A shift crc t=P0 ldc c0,6
rb6:   m=D@A p=D@A shift crc t=P0 jnz c0,rb6
       m=D@A p=D@A shift crc t=P0 ld.A
       m=D@A p=D@A shift crc t=P0 ldc c0,6
rb7:   m=D@A p=D@A shift crc t=P0 jnz c0,rb7
       m=D@A p=D@A shift crc t=P0 ldc c0,16
rc:    m=D@A p=D@A crcout t=P0 jnz c0,rc
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       m=1@B p=1@B soft t=1
       ldc c1,5 t=1
rw: m=0@B p=1@B soft obs=full t=1 jf rw
       sync=m:rise by=B nowdt
       jnz c1,rw
       t=P1
       t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       m=0@A p=0@A t=P0
       t=P0
       t=P0
       t=P0
       m=1@A p=1@A t=P0
       t=P0
       m=0@A p=0@A t=P0
       m=1@A p=1@A t=P0
       t=P0 ldc c0,16
       m=0@A p=0@A t=P0 crcclr
re:    m=D@A p=D@A crcout t=P0 jnz c0,re
       m=0@A p=1@A t=P0                             ; SE0, SE0, J
       t=P0
       m=1@A p=1@A t=P0
       jmp dat t=1

low:   k=0@A halt
