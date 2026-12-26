# spi controller for displays with 9 bit words and one data wire, cs uio0, sda uio1, sck uio3
# queue 0 takes 9 bits, first of them picks command or data, plus 0x200 on last word of a frame
# 0x600 reads a byte and ends a frame, queue 1 gets that byte
.equ HALF 2
.equ READ 6             # half period while reading, displays answer slower than they listen

        wire in=uio1 ck=uio3 out=uio1
        mov p, HALF
        mov q, READ
        pin uio0, high
        do 1 { now: d0 c0 }
idle:   pull x, 0
        pin uio0, low
word:   do 1 { now: }
        bset x, 10, read
        mov io, x
        do 9 now { p: put c0 ; p: c1 }
        jmp done
read:   do 8 now { q: dz c0 ; q: c1 get }
        push 1, io
done:   do 1 { p: }
        bset x, 9, end
        pull x, 0
        jmp word
end:    do 1 { now: c0 }
        do 1 { p: }
        pin uio0, high
        jmp idle
