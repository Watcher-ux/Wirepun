; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; I2C register read (write-then-read): START, addr+W, ACK, register, ACK, repeated START,
; addr+R, ACK, then N bytes from the target. The controller ACKs every byte but the last
; and NACKs the last, then STOP. MSB first, open-drain SCL and SDA.
; Party A = controller (owns SCL, the address and register bits, its ACK/NACK),
; party B = target (owns its ACKs and the data bits it sends).
; Role A: controller. TX FIFO: addr+W, register, addr+R. RX FIFO: the N data bytes.
; Role B: target. TX FIFO: the N data bytes. RX FIFO: addr+W, register, addr+R.
; Role MON: passive sniffer: checks START, repeated START, every ACK, the final NACK and
;   STOP; RX FIFO gets all 3 + N bytes in order.
; SCL low = 2 rows of P0, SCL high = 1 row of P1 (each + 1 clock):
;   100 kHz: P0 = 179, P1 = 239 (low 6.0 us, high 4.0 us: 600 cycles, 100 kHz at most)
;   400 kHz: P0 = 49,  P1 = 49  (low 1.67 us, high 0.83 us: 150 cycles, 400 kHz at most)
; I2C needs low >= 4.7 / 1.3 us and high >= 4.0 / 0.6 us at 100 / 400 kHz (60 MHz clock).
; N (bytes to read) is the immediate of `ldc c1` in the row marked N below.
; No clock stretching: see i2c_read_cs.pasm for a controller that waits for it.
; prove: bytes_a=3 bytes_b=2 p0=4 depth=1400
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
       scl=1@A sda=D@A shift sync=scl:rise t=P1   ; target and MON sample on the rise
       scl=0@A sync=scl:fall t=P0 jnz c0,wbit
       sda=0@B t=P0 soft st.A                     ; target ACK; target and MON store the byte
       scl=1@A sda=0@B sync=scl:rise t=P1         ; controller and MON check the ACK
       scl=0@A sync=scl:fall t=P0 jnz c1,wmore
       sda=1@A t=P0                               ; repeated START: SDA up while SCL low
       scl=1@A sda=1@A sync=scl:rise t=P1
       scl=1@A sda=0@A sync=sda:fall t=P0         ; SDA falls while SCL high
       scl=0@A sync=scl:fall t=P0 ld.A ldc c0,8   ; controller loads addr+R
abit:  sda=D@A t=P0
       scl=1@A sda=D@A shift sync=scl:rise t=P1
       scl=0@A sync=scl:fall t=P0 jnz c0,abit
       sda=0@B t=P0 soft st.A                     ; target ACKs addr+R
       scl=1@A sda=0@B sync=scl:rise t=P1
       scl=0@A sync=scl:fall t=P0 ld.B ldc c1,2   ; N = 2; target loads its first byte
       ldc c0,8
dbit:  sda=D@B t=P0                               ; target bit, changes while SCL low
       scl=1@A sda=D@B shift sync=scl:rise t=P1   ; controller and MON sample on the rise
       scl=0@A sync=scl:fall t=P0 jnz c0,dbit
       st.B jnz c1,mack                           ; controller and MON store; more bytes?
       sda=1@A t=P0                               ; last byte: NACK (SDA left high)
       scl=1@A sda=1@A sync=scl:rise t=P1         ; target and MON check the NACK
       scl=0@A sync=scl:fall t=P0
stop:  sda=0@A t=P0
       scl=1@A sda=0@A sync=scl:rise t=P1
       sda=1@A scl=1@A sync=sda:rise t=P0 frame jmp idle   ; STOP: SDA rises while SCL high
mack:  sda=0@A t=P0                               ; controller ACK
       scl=1@A sda=0@A sync=scl:rise t=P1         ; target and MON check the ACK
       scl=0@A sync=scl:fall t=P0 ld.B ldc c0,8   ; target loads the next byte
       jmp dbit
wmore: ld.A jmp wbyte                             ; controller: next byte to write

; error handling (the engine jumps here on any hard error)
abort: scl=0@A t=P0                               ; controller: clean STOP
       sda=0@A t=P0
       scl=1@A t=P0
       sda=1@A t=P0 jmp idle
resync: scl=1@A sda=1@A sync=sda:rise nowdt soft jf resync  ; listeners: SDA rise with SCL high = STOP
       jmp idle
