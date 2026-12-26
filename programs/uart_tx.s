# uart transmitter, bytes from queue 0 to uo0
.equ BIT 521

        wire out=uo0
        mode lsb
        mov p, BIT
        do 1 { now: d1 }
loop:   pull x, 0
        do 1 { now: d0 }        # start bit sets time for every later edge
        mov io, x
        do 8 { p: put }
        do 2 { p: d1 }          # stop bit begins, then ends
        jmp loop
