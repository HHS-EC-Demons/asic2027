# radio remote control on uo0, codes of pt2262, ev1527 and their many copies
# queue 0 takes 0x100 times how often a code goes out, plus its first 8 pulses, then 16 pulses
# a 1 is a long pulse, and pt2262 takes two for an input, 00 for low, 11 for high, 01 for open
.equ T 21000            # 350 us, short pulses last one and long ones three

        wire out=uo0
        mov p, T
        mov q, 2*T
        do 1 { now: d0 }
loop:   pull y, 0
        pull x, 0
        st x, [my+1]
        shl x, y, 8
        st x, [my+0]
        shr y, 8
        add y, 1                # a sync before first code and after each
        do 1 { now: }
        jmp sync
code:   ld x, [my+0]
        mov z, 24
bit:    shr io, x, 15
        shl x, 1
        do 1 { p: d1 ; p: put }
        do 1 { q: d0 }
        dec z, more
sync:   do 1 { p: d1 ; p: d0 }  # one unit high, 31 low
        do 15 { p: ; p: }
        dec y, code
        jmp loop
more:   bne z, 16, bit
        ld x, [my+1]
        jmp bit
