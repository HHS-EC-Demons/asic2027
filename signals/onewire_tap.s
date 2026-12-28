# 1-wire listener on uio0, drives nothing
# queue 1 gives each bit as 0 or 1, 2 for a reset, then 3 if a device answers or 4 if none does
# commands 0x3c and 0x69 start overdrive speed, and a reset of 480 us ends it
.equ ONE 900/4          # low for less than 15 us
.equ RESET 28800/4      # low for 480 us or more
.equ FAST_ONE 120/4     # low for less than 2 us
.equ FAST_RESET 2880/4  # low for 48 us or more

        wire in=uio0 ck=uio0
        mov p, 0                # 1 at overdrive speed
        mov q, 0                # a command so far
next:   mode
        do 1 { fall: }
        mov x, t
        do 1 { rise: }
        mov y, t
        sub x, y, x
        shr x, 2
        bge x, RESET, slow
        beq p, 1, fast
        mov z, 1
        blt x, ONE, tell
        mov z, 0
tell:   push 1, z
        beq q, 0, next
        shr q, 1
        shl z, 8
        or q, z
        bclr q, 0, next         # a command has 8 bits
        beq q, 0x3c*2+1, faster
        beq q, 0x69*2+1, faster
        mov q, 0
        jmp next
faster: mov p, 1
        mov q, 0
        jmp next
fast:   bge x, FAST_RESET, reset
        mov z, 1
        blt x, FAST_ONE, tell
        mov z, 0
        jmp tell
slow:   mov p, 0
reset:  mov h, none
        mov z, 2
        push 1, z
        mov q, 3600             # a device answers within 60 us
        beq p, 0, wait
        mov q, 360              # or 6 us
wait:   mode limit
        do 1 { fall: }
        mode
        do 1 { rise: }
        mov z, 3
        push 1, z
        mov q, 0x100
        jmp next
none:   mov z, 4
        mov q, 0
        jmp tell
