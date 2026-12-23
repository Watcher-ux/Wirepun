; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; I2C register read where an engine TARGET stretches the clock (needs readback, row bit 40).
; Same transaction as i2c_read_cs.pasm. Two changes:
; 1. Before each data byte the target takes SCL low itself (a row owned by B and timed
;    by B) and loads its byte there. If the host has not pushed that byte yet, the
;    load stalls and the target keeps holding SCL low: real clock stretching, for as
;    long as the host takes.
; 2. The controller's wait rows read back its own released SCL (rb) instead of handing
;    SCL to party B, so an engine target and an outside target are treated the same.
; Roles: A = controller, B = target, MON = sniffer.
; prove: bytes_a=3 bytes_b=2 p0=4 depth=2000
.lanes scl sda
.opendrain scl sda
.bitorder msb
.period P0 49
.period P1 49
.errvec resync          ; listeners: wait for a real STOP, then idle
.errvec.A abort         ; controller: clean STOP, then idle

idle:  scl=1@A sda=1@A ld.A                       ; controller waits for addr+W
       ldc c1,2                                   ; 2 bytes to write: addr+W, register
start: scl=1@A sda=0@A sync=sda:fall t=P0 nowdt   ; START: SDA falls while SCL high
       scl=0@A sync=scl:fall t=P0
wbyte: ldc c0,8
wbit:  sda=D@A t=P0                               ; controller bit, changes while SCL low
       scl=1@A t=1                                 ; let SCL go
cs0:   scl=1@A rb soft obs=full jf cs0             ; read back SCL: wait while it is held low
       scl=1@A sda=D@A shift t=P1 obs=half         ; target and MON sample on the rise
       scl=0@A sync=scl:fall t=P0 jnz c0,wbit
       sda=0@B t=P0 soft st.A                     ; target ACK; target and MON store the byte
       scl=1@A t=1                                 ; let SCL go
cs1:   scl=1@A rb soft obs=full jf cs1             ; read back SCL: wait while it is held low
       scl=1@A sda=0@B t=P1 obs=half               ; controller and MON check the ACK
       scl=0@A sync=scl:fall t=P0 jnz c1,wmore
       sda=1@A t=P0                               ; repeated START: SDA up while SCL low
       scl=1@A t=1                                 ; let SCL go
cs2:   scl=1@A rb soft obs=full jf cs2             ; read back SCL: wait while it is held low
       scl=1@A sda=1@A t=P1 obs=half               
       scl=1@A sda=0@A sync=sda:fall t=P0         ; SDA falls while SCL high
       scl=0@A sync=scl:fall t=P0 ld.A ldc c0,8   ; controller loads addr+R
abit:  sda=D@A t=P0
       scl=1@A t=1                                 ; let SCL go
cs3:   scl=1@A rb soft obs=full jf cs3             ; read back SCL: wait while it is held low
       scl=1@A sda=D@A shift t=P1 obs=half         
       scl=0@A sync=scl:fall t=P0 jnz c0,abit
       sda=0@B t=P0 soft st.A                     ; target ACKs addr+R
       scl=1@A t=1                                 ; let SCL go
cs4:   scl=1@A rb soft obs=full jf cs4             ; read back SCL: wait while it is held low
       scl=1@A sda=0@B t=P1 obs=half               
       scl=0@A sync=scl:fall t=P0 ldc c1,2        ; N = 2
       scl=0@B by=B t=P0 ld.B                     ; target holds SCL low and loads byte 1 (stalls = stretch)
       ldc c0,8
dbit:  sda=D@B t=P0                               ; target bit, changes while SCL low
       scl=1@A t=1                                 ; let SCL go
cs5:   scl=1@A rb soft obs=full jf cs5             ; read back SCL: wait while it is held low
       scl=1@A sda=D@B shift t=P1 obs=half         ; controller and MON sample on the rise
       scl=0@A sync=scl:fall t=P0 jnz c0,dbit
       st.B jnz c1,mack                           ; controller and MON store; more bytes?
       sda=1@A t=P0                               ; last byte: NACK (SDA left high)
       scl=1@A t=1                                 ; let SCL go
cs6:   scl=1@A rb soft obs=full jf cs6             ; read back SCL: wait while it is held low
       scl=1@A sda=1@A t=P1 obs=half               ; target and MON check the NACK
       scl=0@A sync=scl:fall t=P0
stop:  sda=0@A t=P0
       scl=1@A t=1                                 ; let SCL go
cs7:   scl=1@A rb soft obs=full jf cs7             ; read back SCL: wait while it is held low
       scl=1@A sda=0@A t=P1 obs=half               
       sda=1@A scl=1@A sync=sda:rise t=P0 frame jmp idle   ; STOP: SDA rises while SCL high
mack:  sda=0@A t=P0                               ; controller ACK
       scl=1@A t=1                                 ; let SCL go
cs8:   scl=1@A rb soft obs=full jf cs8             ; read back SCL: wait while it is held low
       scl=1@A sda=0@A t=P1 obs=half               ; target and MON check the ACK
       scl=0@A sync=scl:fall t=P0                 
       scl=0@B by=B t=P0 ld.B ldc c0,8            ; target holds SCL low and loads the next byte
       jmp dbit
wmore: ld.A jmp wbyte                             ; controller: next byte to write

; error handling (the engine jumps here on any hard error)
abort: scl=0@A t=P0                               ; controller: clean STOP
       sda=0@A t=P0
       scl=1@A t=P0
       sda=1@A t=P0 jmp idle
resync: scl=1@A sda=1@A sync=sda:rise nowdt soft jf resync  ; listeners: SDA rise with SCL high = STOP
       jmp idle
