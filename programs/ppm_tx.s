# ppm sender for 8 channels on uo0, a channel lasts from one rise to next
# host keeps channel lengths in 8 data words from LENGTHS, 700 to 2300 us
.equ LENGTHS 0
.equ FRAME 20000        # us in all, at most 21000
.equ PULSE 300          # us

        wire out=uo0
        mov q, PULSE*60
        do 1 { now: d1 ; q: d0 }
frame:  mov z, 0
        mov y, FRAME-PULSE
next:   ld x, [z+LENGTHS]
        sub y, x
        sub x, PULSE
        shl p, x, 4
        sub p, x                # 15 clocks for each us, four times
        do 3 { p: }
        do 1 { p: d1 ; q: d0 }
        add z, 1
        bne z, 8, next
        shl p, y, 1
        add p, y                # 3 clocks for each us left, twenty times
        do 16 { p: }
        do 3 { p: }
        do 1 { p: d1 ; q: d0 }
        jmp frame
