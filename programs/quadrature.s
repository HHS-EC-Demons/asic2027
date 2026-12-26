# quadrature decoder, a on ui0 and b on ui1, counts every edge
# data word 0 is a 16 bit position, up when a leads, and a host may write it at any time
# word 1 counts jumps of two edges, which are too fast to follow
.equ POS 0
.equ MISSED 1
.equ MOVE 16            # last levels times 4 plus new ones
.equ JUMP 2
.word MOVE 0 1 -1 JUMP  -1 0 JUMP 1  1 JUMP 0 -1  JUMP -1 1 0

        mov q, pins
        shr q, 8
        and q, 3
loop:   mov x, pins
        shr x, 8
        and x, 3
        shl z, q, 2
        or z, x
        mov q, x
        ld p, [z+MOVE]
        beq p, 0, loop
        beq p, JUMP, missed
        ld y, [POS]
        add y, p
        st y, [POS]
        jmp loop
missed: ld y, [MISSED]
        add y, 1
        st y, [MISSED]
        jmp loop
