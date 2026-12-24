; AM2302 / DHT22 sensor wire, both ways. One file, one engine a side, 4 MHz.
; SENSOR (role A): waits for the host's start pulse, answers and sends 5 bytes. Helper h carries each bit during its low time, so the program can branch
; on it: the high time is P1 = 26 us for a 0, and P2 = 44 us more for a 1.
; HOST (role B): pulls low for 1.3 ms, lets go, waits for the answer and looks 49 us after each rise: still high = 1.
.lanes sda h
.opendrain sda
.bitorder msb
sensor: sda=1@A h=1@A ld.A ldc c1,5
        sync=sda:fall by=B nowdt
        sync=sda:rise by=B nowdt
        sda=1@A t=P1                              ; wait
        sda=0@A t=P1 ldc c0,2                     ; response: 3 x P1 low, 3 x P1 high
r0:     t=P1 jnz c0,r0
        sda=1@A t=P1 ldc c0,2
r1:     t=P1 jnz c0,r1
        sda=0@A ldc c0,8
bit:    sda=0@A h=D@A shift
        h=1@A rb soft t=1                         ; still sees the bit: flag = 0
        t=P0 jf zero
        sda=1@A t=P2
zero:   sda=1@A t=P1 jnz c0,bit
        sda=0@A jnz c1,more
        t=P0
        sda=1@A frame jmp sensor
more:   ldc c0,8
        ld.A jmp bit

host:   ldc c1,5
        sda=0@B by=B t=P1
        sda=1@B by=B
        sync=sda:fall nowdt                       ; response
        sync=sda:rise nowdt
byte:   ldc c0,8
hb:     sda=D@A shift sync=sda:rise nowdt t=P0 obs=half jnz c0,hb
        st.A jnz c1,byte
        frame halt
