# radio remote control receiver on ui0, high during a pulse, for pt2262, ev1527 and copies
# learns length of a pulse from each pulse, so any remote will do
# queue 1 gives a code when two in a row are equal, first 8 pulses in one word, 16 in next
.equ TICK 600           # 10 us
.equ NEW 0              # private words, a code so far
.equ OLD 2              # last code

        wire in=ui0
        mov p, TICK
        do 1 { now: }
fresh:  mov x, 0xffff
        st x, [my+OLD]
start:  mov z, 0                # pulses so far
gap:    do 1 { p: get }
        beq io, 0, gap
pulse:  mov x, 0
high:   add x, 1
        do 1 { p: get }
        beq io, 1, high
        shl y, x, 3             # a gap of 8 times a pulse is a sync
low:    do 1 { p: get }
        beq io, 1, bit
        dec y, low
        bne z, 24, fresh
        ld x, [my+NEW]          # compare with last code
        ld y, [my+NEW+1]
        ld z, [my+OLD]
        st x, [my+OLD]
        xor z, x
        ld q, [my+OLD+1]
        st y, [my+OLD+1]
        xor q, y
        or z, q
        bne z, 0, start
        push 1, x
        push 1, y
        jmp start

bit:    shl q, x, 3
        sub q, y                # ticks low
        sub q, x                # negative after a long pulse
        shr q, 15
        ld x, [my+NEW+1]
        shl y, x, 1
        or y, q
        st y, [my+NEW+1]
        shr x, 15
        ld y, [my+NEW]
        shl y, 1
        or y, x
        and y, 0xff
        st y, [my+NEW]
        add z, 1
        jmp pulse
