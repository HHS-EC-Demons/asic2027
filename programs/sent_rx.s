# sent receiver on ui0, sae j2716, tick length comes from each sync pulse
# queue 1 gives status and three data nibbles in one word, then three more in low 12 bits
# bit 12 of second word is set for a bad crc
.equ TICK 180           # 3 us, may be off by a quarter
.equ CRC 0
.word CRC 0 13 7 10 14 3 9 4 1 12 6 11 15 2 8 5
.equ LAST 0             # private words, time of last fall
.equ WIDTH 1
.equ UNIT 2             # clocks in a tick
.equ LEAST 3            # 11.5 ticks
.equ HIGH 4             # nibbles so far
.equ LOW 5

        st zero, [my+LAST]
        spawn times
find:   jal p, width
sync:   shr y, x, 3             # sync is 56 ticks, longest nibble 27
        blt y, TICK*42/8, find
        bge y, TICK*70/8, find
        add y, 3
        mov z, 0
seven:  add z, 1
        sub y, 7
        bge y, 7, seven
        st z, [my+UNIT]
        shl y, z, 3
        shl q, z, 2
        add y, q
        shr q, z, 1
        sub y, q
        st y, [my+LEAST]
        mov q, 8
nib:    jal p, width
        st x, [my+WIDTH]
        ld y, [my+LEAST]
        sub x, y
        bset x, 15, odd
        ld y, [my+UNIT]
        mov z, 0
count:  sub x, y
        bset x, 15, got
        add z, 1
        bne z, 16, count
odd:    ld x, [my+WIDTH]        # not a nibble, so it may be next sync
        jmp sync
got:    ld y, [my+LOW]
        ld x, [my+HIGH]
        shl x, 4
        shr p, y, 12
        or x, p
        st x, [my+HIGH]
        shl y, 4
        or y, z
        st y, [my+LOW]
        dec q, nib
        push 1, x
        mov z, 5
        mov q, 6
check:  shl x, 4
        shr p, x, 12
        ld z, [z+CRC]
        xor z, p
        dec q, more
        ld z, [z+CRC]
        xor z, y
        and z, 15
        shr y, 4
        beq z, 0, good
        or y, 0x1000
good:   push 1, y
        jmp find
more:   bne q, 3, check
        shr x, y, 4
        jmp check

# clocks between last two falls
width:  pull x, 2
        ld y, [my+LAST]
        st x, [my+LAST]
        sub x, y
        jr p

times:  wire ck=ui0
fall:   do 1 { fall: }
        mov x, t
        push 2, x
        jmp fall
