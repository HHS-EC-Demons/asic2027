# sent sender on uo0, sae j2716
# queue 0 takes status and three data nibbles in one word, then three more in low 12 bits
# crc goes out behind them, then a pause pulse until next frame
.equ TICK 180           # 3 us, at most 2900
.equ CRC 0
.equ REST 16
.word CRC 0 13 7 10 14 3 9 4 1 12 6 11 15 2 8 5
# clocks from end of its 5 low ticks to end of each nibble
.word REST 7*TICK 8*TICK 9*TICK 10*TICK 11*TICK 12*TICK 13*TICK 14*TICK
.word REST+8 15*TICK 16*TICK 17*TICK 18*TICK 19*TICK 20*TICK 21*TICK 22*TICK

        spawn send
loop:   pull x, 0
        pull y, 0
        shr p, x, 12
        push 2, p               # status is outside crc
        mov z, 5
        mov q, 6
nib:    shl x, 4
        shr p, x, 12
        push 2, p
        ld z, [z+CRC]
        xor z, p
        dec q, more
        ld z, [z+CRC]
        push 2, z
        jmp loop
more:   bne q, 3, nib
        mov x, y
        jmp nib

# nibbles from queue 2 to wire
send:   wire out=uo0
        mov p, 5*TICK
        do 1 { now: d1 }
frame:  pull z, 2
        mov q, 17*TICK
        do 1 { now: d0 ; p: d1 }
        do 2 { q: }             # sync is 56 ticks
        mov x, 8
pulse:  do 1 { q: d0 ; p: d1 }
        ld q, [z+REST]
        dec x, next
        do 1 { q: d0 ; p: d1 }  # ends crc, begins pause
        ld q, [REST]
        do 1 { q: }             # at least 12 ticks
        jmp frame
next:   pull z, 2
        jmp pulse
