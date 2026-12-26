# reads nes or snes controllers, latch uio0, clock uio1, data uio2
# a word in queue 0 starts a read, queue 1 gives BITS buttons with first one on top, 1 is pressed
.equ BITS 16            # 8 for nes, 16 for snes
.equ HALF 360           # clocks, 6 us

        mode inv_in
        wire in=uio2 ck=uio1
        mov p, HALF
        pin uio0, low
        do 1 { now: c1 }
next:   pull x, 0
        pin uio0, high
        do 1 { now: ; p: }
        do 1 { p: }
        pin uio0, low
        do 1 { p: }
        mov x, BITS
        beq x, 8, nes
        do 16 { p: get c0 ; p: c1 }
        jmp done
nes:    do 8 { p: get c0 ; p: c1 }
done:   push 1, io
        do 1 { p: }
        jmp next
