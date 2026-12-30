# jtag host, tck uio3, tdi uio1, tdo uio2, tms uio0
# queue 0 takes a bit count from 1 to 8191, plus 0x4000 for an ir scan, then its bits in words, low bit first
# 0x8000 alone resets every tap, queue 1 gives bits read, and each scan ends in run test idle
# do 1 { high: } holds tck high for HALF or longer, however fast our own work between two bits is
.equ HALF 12            # 8 or more

        wire in=uio2 ck=uio3 out=uio1
        mode lsb
        mov p, HALF
        pin uio0, high
        do 1 { now: d1 c1 }
next:   pull x, 0
        do 1 { high: }
        bset x, 15, reset
        pin uio0, high
        do 1 now { p: c0 ; p: c1 }      # select dr
        bclr x, 14, shift
        do 1 { p: c0 ; p: c1 }          # select ir
shift:  and x, 0x3fff
        do 1 { high: }
        pin uio0, low
        do 2 now { p: c0 ; p: c1 }      # capture, then shift
word:   pull y, 0
        blt x, 17, tail
        do 1 { high: }
        mov io, y
        do 16 now { p: put c0 ; p: c1 get }
        push 1, io
        sub x, 16
        jmp word

tail:   st x, [my]
bit:    do 1 { high: }
        bne x, 1, more
        pin uio0, high                  # last bit leaves shift
more:   mov io, y
        do 1 now { p: put c0 ; p: c1 get }
        mov y, io                       # bit 0 is now tdo, so turn y right by one
        shr z, y, 1
        shl y, 15
        or y, z
        dec x, bit
        ld x, [my]
        sub x, zero, x
        shr y, x                        # move bits read down to bit 0
        do 1 { high: }
        do 1 now { p: c0 ; p: c1 }      # update
        do 1 { high: }
        pin uio0, low
        do 1 now { p: c0 ; p: c1 }      # idle
        push 1, y
        jmp next

reset:  pin uio0, high
        do 6 now { p: c0 ; p: c1 }
        do 1 { high: }
        pin uio0, low
        do 1 now { p: c0 ; p: c1 }
        jmp next
