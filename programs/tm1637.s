# tm1637 display driver, clk uio0, dio uio1, both open drain, low bit first
# queue 0 takes a byte, plus 0x100 to start before it, 0x200 to stop after it, or 0x400 to read keys
# queue 1 gives 0 for an answered byte, 1 for none, or a byte of keys
.equ STEP 40            # a third of a clock period

        wire in=uio1 ck=uio0 out=uio1
        mode od
        mov p, STEP
        mov q, STEP*2
        do 1 { now: dz cz }
next:   pull x, 0
        do 1 { now: }
        bclr x, 8, byte
        do 1 { q: d0 ; p: c0 }          # start, dio falls while clk is high
byte:   bset x, 10, keys
        and y, x, 255
        or y, 0x100                     # marks end of byte
bit:    mov io, y
        do 1 { p: put ; p: cz }
        do 1 { p: c0 }
        shr y, 1
        bne y, 1, bit
        do 1 { p: dz ; p: cz }
        do 1 { p: get c0 }
        push 1, io
        jmp tail
keys:   mode od lsb
        do 1 { p: dz }
        do 8 { p: cz ; q: get c0 }
        push 1, io
        mode od
        do 1 { now: }
        do 1 { q: cz ; p: c0 }
tail:   bclr x, 9, next
        do 1 { now: }
        do 1 { p: d0 ; p: cz }          # stop, dio rises while clk is high
        do 1 { p: dz ; q: }
        jmp next
