# swd target, swclk uio2, swdio uio3
# registers sit in pairs at LO and HI, numbered from ap, read, a2, a3 with ap as bit 0
# an ap read gives value of an ap read before it, and number 14 gives it once more
.equ LO 0
.equ HI 16
.equ ACK 32             # answers for dp and ap, 1 ok, 2 wait, 4 fault
.word LO 0 0 0x1477 0 0 0 0 0 0 0 0 0 0 0 0 0
.word HI 0 0 0x2ba0 0 0 0 0 0 0 0 0 0 0 0 0 0
.word ACK 1 1

        wire in=uio3 ck=uio2 out=uio3
        mode lsb
        do 1 { now: dz }
dead:   mov h, dead             # only a line reset wakes this port
        do 16 { rise: is1 }
        do 16 { rise: is1 }
        do 9 { rise: is1 }
seen:   mov h, live
ones:   do 1 { rise: is1 }
        jmp ones

write:  do 1 { rise: dz ; rise: }
        beq z, 2, abort
        mov h, spoilt
        do 16 { rise: get }
        mov x, io
        do 16 { rise: get }
        mov y, io
        xor p, x, y
        par io, p, 0xffff
        do 1 { rise: ismatch }
        st x, [z+LO]
        st y, [z+HI]
live:   mov h, start
idle:   do 16 { rise: is0 }
        jmp idle

start:  mov h, dead
        do 5 { rise: get }      # ap, read, a2, a3, parity
        mov x, io
        par y, x, 31
        bne y, 0, dead
        do 1 { rise: is0 }      # stop
        and z, x, 1
        ld p, [z+ACK]
        and z, x, 15
        do 1 { rise: is1 }      # park
        bset z, 0, ap
        or z, 2                 # a dp write lands where reads find it
ap:     mov io, p
        do 3 { rise: put }
        bne p, 1, over
        bclr x, 1, write
        ld io, [z+LO]
        do 16 stream { rise: put }
        ld io, [z+HI]
        ld x, [z+LO]
        ld y, [z+HI]
        xor x, y
        par x, x, 0xffff
        bclr z, 0, tail
        ld y, [z+LO-2]          # fetch for next ap read
        st y, [LO+3]
        st y, [LO+7]
        st y, [LO+11]
        st y, [LO+15]
        st y, [LO+14]
        ld y, [z+HI-2]
        st y, [HI+3]
        st y, [HI+7]
        st y, [HI+11]
        st y, [HI+15]
        st y, [HI+14]
tail:   sync
        mov io, x
        do 1 { rise: put }
over:   do 1 { rise: dz ; rise: }
        jmp live

abort:  mov x, 1                # clears a fault
        st x, [ACK+1]
        do 16 { rise: }
        do 16 { rise: }
        do 1 { rise: }
        jmp live

spoilt: add y, 1
        bne y, 0, fault
        mov h, dead             # all ones so far, so this may be a line reset
        do 15 { rise: is1 }
        jmp seen
fault:  mov x, 4
        st x, [ACK+1]
        jmp live
