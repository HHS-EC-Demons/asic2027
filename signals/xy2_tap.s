# xy2-100 listener, clock uio0, sync uio1, one data wire uio2, drives none of these
# queue 1 gives 20 bits of a frame in two words

        mark uio0
        rewind 4
        mode tape
frame:  wire in=tape2 ck=tape0
        do 10 { fall: get }
        mov x, io
        do 10 { fall: get }
        mov z, io
        wire in=tape1 ck=tape0
        do 1 { now: get }
        mov y, io
        bset y, 0, find         # sync is low for a last bit only
        push 1, x
        push 1, z
        jmp frame
find:   do 1 { fall: get }
        mov y, io
        bset y, 0, find
        jmp frame
