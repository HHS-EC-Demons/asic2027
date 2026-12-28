# 1-wire listener on uio0, drives nothing
# queue 1 gives each bit as 0 or 1, 2 for a reset, then 3 if a device answers or 4 if none does
.equ ONE 900/16         # low for less than 15 us
.equ RESET 28800/16     # low for 480 us or more

        wire in=uio0 ck=uio0
        mov h, none
next:   mode
        do 1 { fall: }
        mov x, t
        do 1 { rise: }
        mov y, t
        sub x, y, x
        shr x, 4
        bge x, RESET, reset
        mov z, 1
        blt x, ONE, tell
        mov z, 0
tell:   push 1, z
        jmp next
reset:  mov z, 2
        push 1, z
        mov q, 3600             # 60 us
        mode limit
        do 1 { fall: }
        mode
        do 1 { rise: }
        mov z, 3
        jmp tell
none:   mov z, 4
        jmp tell
