# uart transmitter for one format, 8 data bits and no parity, bytes from queue 0 to uo0
# no gap stays between bytes down to BIT 2, which is 30 Mbaud
.equ BIT 2              # clocks per bit

        wire out=uo0
        mode lsb
        mov p, BIT-1
        do 1 { now: d1 }
loop:   pull x, 0
        shl x, 1                # start bit
        or x, 0x200             # stop bit
        mov io, x
        bset stat, 2, loop      # a running burst takes it with no gap
        do 10 stream { now: put ; p: }
        jmp loop
