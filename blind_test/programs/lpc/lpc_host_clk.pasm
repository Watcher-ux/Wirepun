; LPC host, LCLK and LFRAME#: 15 clocks of 1 MHz with LFRAME# low for the second one. Started together with lpc_host_lad.pasm.
.lanes lclk lframe x y
.period P0 29
       lclk=0@A lframe=1@A t=P0 ldc c0,13
       lclk=1@A t=P0
       lclk=0@A lframe=0@A t=P0                  ; START
       lclk=1@A t=P0                             ; rising edge of clock 1
rest:  lclk=0@A lframe=1@A t=P0
       lclk=1@A t=P0 jnz c0,rest
       lclk=0@A halt
