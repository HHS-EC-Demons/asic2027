# sda2506 memory controller, ce uio0, data uio1, clk uio3
# queue 0 takes a 7 bit address and queue 1 gives its byte
# 0x80 added erases that byte to 0xff, 0x180 writes zeros of a byte in next word, and both give a 1 at their end
.equ HALF 300           # 100 kHz
.equ PROG 20            # milliseconds of an erase or a write
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio1, STILL
        mode lsb
        wire in=net0 ck=uio3 out=uio1
        mov p, HALF
        pin uio0, high
        do 1 { now: dz c0 }
next:   pull x, 0
        do 1 { now: }
        bclr x, 8, addr
        pull io, 0
        do 8 { p: put c0 ; p: c1 }
addr:   mov io, x
        do 8 { p: put c0 ; p: c1 }
        bset x, 7, change

        do 1 { p: dz c0 ; p: }
        pin uio0, low
        do 1 { p: }
        do 1 { p: c1 ; p: c0 }  # data comes on
        do 7 { p: get c1 ; p: c0 }
        mov x, io
        do 1 { p: get }
        shl y, io, 7
        or x, y
end:    pin uio0, high
        push 1, x
        do 1 { now: dz ; p: }
        jmp next

# data is high for an erase and low for a write until programming starts
change: do 1 { p: c0 }
        do 1 { now: d1 }
        bclr x, 8, start
        do 1 { now: d0 }
start:  do 1 { p: }
        pin uio0, low
        do 1 { p: }
        do 1 { p: c1 ; p: c0 }
        mov y, PROG
        mov p, 60000
wait:   do 1 { p: }
        dec y, wait
        mov p, HALF
        mov x, 1
        jmp end
