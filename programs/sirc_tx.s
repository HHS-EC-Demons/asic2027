# sony sirc infrared sender on uo0
# queue 0 takes a bit count, 12, 15 or 20, then bits low first, in two words if above 16
.equ T 36000            # 600 us
.equ ON 500             # carrier of 40 kHz, a third of it lit
.equ OFF 1000
.equ FRAME 75           # units from one frame to a next, 45 ms

        pin net0, low
        spawn light
        wire out=net0
        mov p, T
loop:   pull z, 0
        pull x, 0
        mov y, 0
        blt z, 17, head
        pull y, 0
head:   do 1 { now: d1 }
        do 3 { p: }
        do 1 { p: d0 }          # 4 units on
        mov q, FRAME-4
bit:    do 1 { p: d1 }          # 1 unit off, then 1 on for a 0 and 2 for a 1
        sub q, 2
        bclr x, 0, short
        do 1 { p: }
        sub q, 1
short:  do 1 { p: d0 }
        shr x, 1
        bclr y, 0, low
        or x, 0x8000
low:    shr y, 1
        dec z, bit
quiet:  do 1 { p: }
        dec q, quiet
        jmp loop

# carrier while net0 is high
light:  wire ck=net0 out=uo0
        mov p, ON
        mov q, OFF
        mov h, dark
dark:   guard off
        do 1 { now: d0 }
        do 1 { rise: d1 }
        guard net0 low
        do 1 stream { p: d0 ; q: d1 }
        sync
