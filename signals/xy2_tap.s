# xy2-100 listener, clock uio0, sync uio1, one data wire uio2, drives none of these
# queue 1 gives 20 bits of a frame in two words

        mark uio0
        rewind 4
        mode tape
        mov z, 0
seek:   wire in=tape2 ck=tape0  # x and z keep all bits until a first low of sync, since other clocks may come before
        do 1 { fall: get }
        shl x, 1
        shr y, z, 15
        or x, y
        shl z, 1
        or z, io
        wire in=tape1 ck=tape0
        do 1 { now: get }
        bset io, 0, seek        # sync is low for a last bit only
        shl x, 6
        shr y, z, 10
        or x, y
        and x, 1023
        and z, 1023
        jmp tell
frame:  wire in=tape2 ck=tape0
        do 10 { fall: get }
        mov x, io
        do 10 { fall: get }
        mov z, io
        wire in=tape1 ck=tape0
        do 1 { now: get }
        bset io, 0, find
tell:   push 1, x
        push 1, z
        jmp frame
find:   do 1 { fall: get }
        bset io, 0, find
        jmp frame
