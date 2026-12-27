# tlc5620 controller, clk uo0, data uo1, load uo2, ldac uo3
# queue 0 takes 2 bits of output, 1 of range and 8 of value, plus 0x800 to hold outputs until a later word
.equ HALF 30            # 1 MHz

        wire ck=uo0 out=uo1
        mov p, HALF
        pin uo2, high
        pin uo3, high
        do 1 { now: d0 c0 }
next:   pull x, 0
        mov io, x
        do 11 now { p: put c1 ; p: c0 }
        do 1 { p: }
        pin uo2, low
        do 1 { now: ; p: }
        pin uo2, high
        do 1 { now: ; p: }
        bset x, 11, next
        pin uo3, low            # all outputs move at once
        do 1 { now: ; p: }
        pin uo3, high
        do 1 { now: ; p: }
        jmp next
