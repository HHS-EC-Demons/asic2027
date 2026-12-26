# mdio controller for clause 22 and 45, mdc uio2, mdio uio3
# queue 0 takes 16 bits of start, operation, phy, register and turnaround, then data unless this is a read
# queue 1 gives 0 for a write, and for a read it gives 0 then data, or 1 then junk if no phy answers
.equ HALF 12            # 11 or more, 12 gives 2.5 MHz

        wire in=uio3 ck=uio2 out=uio3
        mov p, HALF
        do 1 { now: dz c1 }
next:   pull x, 0
        bset x, 13, read
        pull y, 0
        do 1 { now: d1 }
        do 16 { p: c0 ; p: c1 }
        do 16 { p: c0 ; p: c1 }
        mov io, x
        do 16 { p: put c0 ; p: c1 }
        mov io, y
        do 16 { p: put c0 ; p: c1 }
        do 1 { p: dz c0 ; p: c1 }
        push 1, zero
        jmp next

read:   do 1 { now: d1 }
        do 16 { p: c0 ; p: c1 }
        do 16 { p: c0 ; p: c1 }
        shr io, x, 2
        do 14 { p: put c0 ; p: c1 }
        do 1 { p: dz c0 ; p: c1 }       # turnaround, then a phy drives 0
        do 1 { p: c0 ; p: c1 get }
        mov x, io
        do 16 { p: c0 ; p: c1 get }
        do 1 { p: c0 ; p: c1 }
        push 1, x
        push 1, io
        jmp next
