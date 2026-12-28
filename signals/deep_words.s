
# gives words of deep.s to queue 1
tell:   ld y, [HEAD]
        sub y, z
        beq y, 0, tell
        ld x, [z]
        push 1, x
        add z, 1
        and z, 511
        bne z, 0, told
        mov z, RING
told:   st z, [TAIL]
        jmp tell
