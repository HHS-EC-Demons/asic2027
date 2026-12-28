# hewlett packard signature listener, clock uio0, data uio1, start uio2, stop uio3, drives none of these
# queue 1 gives 16 bits left by all data between a rise of start and a rise of stop
.equ TAPS 0x291

        wire in=uio1 ck=uio0
shut:   do 1 { fall: ; now: get }
        mov q, pins
        mov y, io
        bset q, 2, shut
arm:    do 1 { fall: ; now: get }
        mov q, pins
        mov y, io
        bclr q, 2, arm
        mov x, 0
        jmp high

one:    do 1 { fall: ; now: get }
        mov q, pins
        mov y, io
high:   par z, x, TAPS          # for as long as stop is high
        xor y, z
        shl y, 15
        shr x, 1
        or x, y
        bset q, 3, one
two:    do 1 { fall: ; now: get }
        mov q, pins
        mov y, io
        bset q, 3, over
        par z, x, TAPS
        xor y, z
        shl y, 15
        shr x, 1
        or x, y
        jmp two
over:   push 1, x
        bset q, 2, shut
        jmp arm
