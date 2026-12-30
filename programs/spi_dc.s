# spi controller for displays with a wire for data or command, cs uio0, sda uio1, d/c uio2, sck uio3
# queue 0 takes a byte, plus 0x100 for data and 0x200 on last byte of a frame, queue 1 gives 0 once this frame is over
.equ HALF 8             # 3.75 MHz

        wire ck=uio3 out=uio1
        mov p, HALF
        pin uio0, high
        pin uio2, high
        do 1 { now: d0 c0 }
idle:   pull x, 0
        pin uio0, low
byte:   bset x, 8, data
        pin uio2, low
        jmp send
data:   pin uio2, high
send:   mov io, x
        do 8 now { p: put c0 ; p: c1 }
        do 1 { p: c0 }
        bset x, 9, end
        pull x, 0
        jmp byte
end:    do 1 { p: }
        pin uio0, high
        push 1, zero
        jmp idle
