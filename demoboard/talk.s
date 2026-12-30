# pairs of threads talk over wires of their own in any line coding, 4 words from one to another
# a row of 8 words for each slot says what its thread does
#   0 wires, and bit 15 for one which listens    1 line coding    2 clocks a bit    3 coding of levels before a first bit
#   4 to 7 words to say, or words heard
.equ FLAG 126           # a host sets bit 0 once all have started, and then bit 1
.equ GAP 1200           # clocks from a start edge to a first bit

start:  mov z, id
        shl z, 3
        ld p, [z+2]
        ld y, [z]
        mov pins, y
        ld x, [z+3]
        mov mode, x
        bset y, 15, hear

        mov y, GAP
        sub q, y, p
        do 1 { now: d1 }
send:   ld x, [FLAG]
        bclr x, 1, send
        do 1 { now: d0 }        # this edge starts both
        ld x, [z+1]
        mov mode, x
        do 1 { q: }
        ld io, [z+4]
        do 16 stream { p: put }
        ld io, [z+5]
        ld io, [z+6]
        ld io, [z+7]
        sync
        mode
        do 1 { p: d1 ; p: dz cz }
        halt

hear:   shr x, p, 1
        add x, p
        mov y, GAP
        sub q, y, x             # so each bit is heard at its middle
wait:   ld x, [FLAG]
        bclr x, 0, wait
        do 1 { fall: ; p: get }
        mov x, io
        ld x, [z+1]
        mov mode, x
        do 1 { q: }
        do 16 stream { p: get }
        st io, [z+4]
        st io, [z+5]
        st io, [z+6]
        st io, [z+7]
        idle
        halt
