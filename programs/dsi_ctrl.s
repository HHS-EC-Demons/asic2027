# dsi lighting controller on uo0, low when idle
# queue 0 takes light levels, 0 is off and 255 is full
.equ TE 50000           # half a bit, 833.3 us

        wire out=uo0
        mov p, TE
        do 1 { now: d0 }
loop:   pull x, 0
        do 1 { now: d1 }        # start bit is low then high, so its first half looks idle
        mov io, x
        do 8 { p: put ; p: putn }       # a 1 is high then low
        do 6 { p: d0 }          # four stop bits, then first half of a next start bit
        jmp loop
