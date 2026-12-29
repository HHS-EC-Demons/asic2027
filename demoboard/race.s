# one secret number and 14 guesses, each guess but one is false, and what is left tells its own number
next:   mov h, none
        pull y, 0
        fork 14
        xor z, x, y
        claim z == 0
        push 1, x
        jmp next
none:   mov x, 255              # all were false, so a last one came here
        push 1, x
        jmp next
