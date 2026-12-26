# eight servos on uio0 to uio7, all rising on one clock
# host keeps pulse lengths in data words 0 to 7, 500 to 2500 us
.equ FRAME 20000        # us between rises, at most 21000

        do 1 { now: }
        mov y, 0x3ff            # no in, no ck, out on uio0
        mov z, 0
each:   spawn servo             # copies y, z and time of last event
        add y, 0x400
        add z, 1
        bne z, 8, each
        halt

servo:  mov pins, y
        mov p, 1200
        do 1 { p: d0 ; p: d1 }
frame:  ld x, [z]
        shl y, x, 4
        sub p, y, x             # 15 clocks for each us, four times
        do 3 { p: }
        do 1 { p: d0 }
        mov y, FRAME
        sub y, x
        shl p, y, 1
        add p, y                # 3 clocks for each us left, twenty times
        do 16 { p: }
        do 3 { p: }
        do 1 { p: d1 }
        jmp frame
