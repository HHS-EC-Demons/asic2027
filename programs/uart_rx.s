# uart receiver, bytes from ui0 to queue 1
.equ BIT 521                    # clocks, so 115,200 baud at 60 MHz

        wire in=ui0 ck=ui0      # levels and edges come from one pad
        mode lsb
        mov p, BIT
        mov q, BIT/2
        mov h, loop             # a false claim leads here, so a bad stop bit drops this byte
loop:   do 1 { fall: ; q: is0 } # a start bit is still low in its middle
        do 8 { p: get }
        do 1 { p: is1 }
        push 1, io
        jmp loop
