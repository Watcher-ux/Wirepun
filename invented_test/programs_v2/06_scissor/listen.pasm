; SCISSOR-2, receiver. 60 MHz: 500 ns = 30 clocks.
.lanes req dat
.opendrain req
.bitorder msb
.errvec.B quiet
; role B, P0=29 P1=26 P2=160
idle:  req=0@A dat=0@A sync=req:fall nowdt obs=half t=P0
       req=1@A sync=req:rise obs=edge ldc c0,3
       req=1@A sync=dat:any obs=track t=P1
b0:    dat=D@A req=1@A shift soft sync=dat:any obs=track t=P0 jf end    ; REQ low here = the end
hi:    dat=D@A req=1@A shift sync=dat:any obs=track t=P0 jnz c0,hi
       req=0@B by=B t=P1 ldc c0,4
       req=1@B by=B t=1
       req=1@A sync=dat:any obs=track t=P0
lo:    dat=D@A req=1@A shift sync=dat:any obs=track t=P0 jnz c0,lo
       req=0@B by=B t=P1 st.A ldc c0,3
       req=1@B by=B t=1
       req=1@A sync=dat:any obs=track t=P0 jmp b0
end:   dat=0@A obs=full t=P0
       req=1@A dat=0@A obs=full t=1 frame jmp idle
quiet: req=1@B by=B t=1
       sync=dat:any obs=track t=P2
       req=1@A dat=0@A soft obs=full t=1 jf quiet
       obs=full t=1 jmp idle
