
# gives bytes of deep.s to queue 1 in pieces, a count of 1 to 32 bytes first, then two bytes a word
# an odd byte comes alone, and pieces grow while a host is behind
tell:   ld y, [HEAD]
        sub y, z
        beq y, 0, tell
        blt y, 512-RING, part
        mov y, 512
        sub y, z
part:   blt y, 32, some
        mov y, 32
some:   push 1, y
pair:   ld x, [z]
        add z, 1
        sub y, 1
        beq y, 0, last
        shl x, 8
        ld q, [z]
        or x, q
        add z, 1
        sub y, 1
last:   push 1, x
        bne y, 0, pair
        and z, 511
        bne z, 0, told
        mov z, RING
told:   st z, [TAIL]
        jmp tell
