# radio remote control listener on uio0, high during a pulse, for pt2262 and copies, drives nothing
# queue 1 gives last 24 pulses before each long gap, first 8 in one word and 16 in next, a 1 for a long pulse
.equ TICK 600           # 10 us
.equ CODE 0             # private words

        wire in=uio0
        mov p, TICK
        do 1 { now: }
start:  mov z, 0                # pulses so far, up to 24
gap:    do 1 { p: get }
        beq io, 0, gap
pulse:  mov x, 0
high:   add x, 1
        do 1 { p: get }
        beq io, 1, high
        shl y, x, 3             # a gap of 8 times a pulse ends a code
low:    do 1 { p: get }
        beq io, 1, bit
        dec y, low
        blt z, 24, start
        ld x, [my+CODE]
        push 1, x
        ld x, [my+CODE+1]
        push 1, x
        jmp start

bit:    shl q, x, 3
        sub q, y                # ticks low
        sub q, x                # negative after a long pulse
        shr q, 15
        ld x, [my+CODE+1]
        shl y, x, 1
        or y, q
        st y, [my+CODE+1]
        shr x, 15
        ld y, [my+CODE]
        shl y, 1
        or y, x
        and y, 0xff
        st y, [my+CODE]
        beq z, 24, pulse
        add z, 1
        jmp pulse
