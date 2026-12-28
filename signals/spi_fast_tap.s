# spi listener for clocks above 5 MHz, select uio0, clock uio1, one data wire uio2, drives none of these
# queue 2 gives each whole byte of a frame, high bit first
.equ EDGE 0             # 2 to sample on a fall

        spawn deep
        mov mode, EDGE
        wire in=uio2 ck=uio1
        mov h, rest
rest:   guard off
        do 8 stream { rise: get }       # runs before a select, so a first clock edge may come at once
high:   mov q, pins
        bset q, 0, high
        guard uio0 high
byte:   push 2, io
        jmp byte
