# xy2-100 sender for a laser scan head, clk uio0, sync uio1, x uio2, y uio3
# queue 0 takes x and y, a pair leaves with each frame of 20 bits, and a last pair repeats
.equ HALF 15            # 2 MHz
.equ LEAD 200           # clocks from first event to first frame
.equ POS 0              # x and y of next frame
.word POS 0x8000 0x8000

        wire ck=uio0 out=uio1
        do 1 { now: d0 c0 }
        mov p, LEAD             # copies of a thread count from this same event
        spawn clock
        wire out=uio2
        mov z, POS
        spawn axis
        wire out=uio3
        add z, 1
        spawn axis
        wire ck=uio1
next:   pull x, 0
        pull y, 0
        do 1 { fall: }          # both axes fetch soon after this
        st x, [POS]
        st y, [POS+1]
        jmp next

# sync is low on last bit
clock:  mov io, 0x3ff
        do 10 stream { p: put c1 ; p: c0 }
        mov p, HALF
low:    mov io, 0x3fe
        mov io, 0x3ff
        jmp low

# 001, 16 bits, then a bit which makes number of ones even
axis:   ld x, [z]
        shr y, x, 9
        or io, y, 0x80
        do 10 stream { p: put ; p: }
        mov p, HALF
        jmp rest
frame:  ld x, [z]
        shr y, x, 9
        or io, y, 0x80
rest:   par y, x, 0xffff
        xor y, 1
        shl x, 1
        or io, x, y
        jmp frame
