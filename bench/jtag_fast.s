# jtag host for fast devices, tck uio3, tdi uio1, tdo uio2, tms uio0
# takes and gives same words as programs/jtag_host.s, but reads tdo on a next fall of tck,
# so slow pads and devices get almost a whole clock instead of half of one
.equ LOW 3
.equ HIGH 2

        wire in=uio2 ck=uio3 out=uio1
        mode lsb
        mov p, HIGH
        mov q, LOW
        pin uio0, high
        do 1 { now: d1 c1 }
next:   pull x, 0
        bset x, 15, reset
        pin uio0, high
        do 1 now { p: c0 ; q: c1 }      # select dr
        bclr x, 14, shift
        do 1 now { p: c0 ; q: c1 }      # select ir
shift:  and x, 0x3fff
        pin uio0, low
        do 2 now { p: c0 ; q: c1 }      # capture, then shift
word:   pull y, 0
        blt x, 17, tail
        mov io, y
        do 16 now { p: get put c0 ; q: c1 }
        shr z, io, 1                    # first bit is from before this word
        do 1 { now: get }               # and its last bit waits on tdo
        shl y, io, 15
        or z, y
        push 1, z
        sub x, 16
        jmp word

tail:   st x, [my]
bit:    bne x, 1, more
        pin uio0, high                  # last bit leaves shift
more:   mov io, y
        do 1 now { p: put c0 ; q: c1 }
        do 1 { now: get }
        shl z, io, 15
        shr y, 1
        or y, z
        dec x, bit
        ld x, [my]
        sub x, zero, x
        shr y, x                        # move bits read down to bit 0
        do 1 now { p: c0 ; q: c1 }      # update
        pin uio0, low
        do 1 now { p: c0 ; q: c1 }      # idle
        push 1, y
        jmp next

reset:  pin uio0, high
        do 6 now { p: c0 ; q: c1 }
        pin uio0, low
        do 1 now { p: c0 ; q: c1 }
        jmp next
