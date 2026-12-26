# spi controller for sensors with one data wire, mode 3, cs uio0, sdio uio1, sck uio3
# queue 0 takes a byte, plus 0x100 on last byte of a frame, or 0x200 to read a byte into queue 1
.equ HALF 8

        wire in=uio1 ck=uio3 out=uio1
        mov p, HALF
        pin uio0, high
        do 1 { now: d1 c1 }
idle:   pull x, 0
        pin uio0, low
        do 1 { now: }
        do 1 { p: }
byte:   bset x, 9, read
        mov io, x
        do 8 now { p: put c0 ; p: c1 }
        jmp done
read:   do 8 now { p: dz c0 ; p: c1 get }
        push 1, io
done:   do 1 { p: }
        bset x, 8, end
        pull x, 0
        jmp byte
end:    pin uio0, high
        do 1 { now: dz }
        do 1 { p: }
        jmp idle
