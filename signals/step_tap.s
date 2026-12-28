# step and direction listener, step uio0, direction uio1, drives neither
# queue 1 gives a position before each step but a first one

        wire in=uio1 ck=uio0
        mov x, 0
        do 1 { rise: ; now: get }
        jmp move
next:   do 1 { rise: ; now: get }
        push 1, x
move:   mov y, io
        bclr y, 0, down
        add x, 1
        jmp next
down:   sub x, 1
        jmp next
