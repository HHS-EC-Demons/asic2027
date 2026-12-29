# sda2506 memory, ce uio0, data uio1, clk uio3, 128 bytes at data words 0 to 127
.equ PROG 10            # milliseconds ce must stay low for an erase or a write
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio1, STILL
        mode lsb od
        wire in=net0 ck=uio3 out=uio1
start:  mov h, run              # ce falls after a control word
        guard uio0 low
        do 1 { now: dz }
bit:    do 1 { rise: get }
        shr x, 1
        shl y, io, 15
        or x, y                 # 8 bits of data, 7 of address, then 1 to change a byte
        jmp bit

run:    mov h, start
        guard uio0 high
        shr z, x, 8
        and z, 127
        bset x, 15, change
        ld io, [z]
        do 8 { fall: put }
        do 1 { fall: dz }
rest:   do 16 { rise: }
        jmp rest

change: do 1 { fall: get }      # high for an erase
        mov y, 0xff
        bset io, 0, wait
        ld y, [z]
        and y, x
        and y, 0xff
wait:   mov p, 60000
        mov q, PROG
ms:     do 1 { p: }
        dec q, ms
        st y, [z]
        jmp rest
