# reader for sle4432 and sle4442 memory cards, rst uo0, clk uo1, io uio0 with a pull up
# queue 0 takes a command plus 256 times an address, then a data byte plus 256 times how many bytes to read
# with none to read queue 1 gives clk cycles a change took, and command 0 alone resets a card and reads 4 bytes
.equ STEP 300           # a quarter of a 50 kHz cycle

        mode lsb od
        wire in=uio0 ck=uo1 out=uio0
        mov p, STEP
        pin uo0, low
        do 1 { now: dz c0 }
next:   pull x, 0
        beq x, 0, reset
        pull y, 0
        do 1 { now: ; p: }
        do 1 { p: c1 ; p: d0 }  # start, io falls while clk is high
        mov z, 16
        jal q, send
        mov x, y
        mov z, 8
        jal q, send
        do 1 { p: c0 ; p: d0 }
        do 1 { p: c1 ; p: dz }  # stop
        do 1 { p: c0 }
        shr y, 8
        beq y, 0, change

# puts y bytes in queue 1, and looks at io twice for each bit, and once more if both differ, each a quarter cycle apart
read:   mov q, 0x100
bit:    do 1 { p: ; p: c1 }
        mov x, pins
        do 1 { p: }
        mov z, pins
        xor x, z
        bclr x, 0, sure
        do 1 { p: }
        mov z, pins
sure:   do 1 { p: c0 }
        and z, 1
        shl z, 9
        or z, q                 # its lowest bit is 0 until eight bits are in
        shr z, 1
        mov q, z
        bclr z, 0, bit
        shr z, 1
        push 1, z
        dec y, read
        pin uo0, high           # ends an answer a card may still give
        do 1 { p: ; p: }
        pin uo0, low
        jmp next

# counts cycles until a card lets go of io
change: do 1 { p: ; p: c1 }
        mov x, pins
        do 1 { p: }
        mov z, pins
        xor x, z
        bclr x, 0, told
        do 1 { p: }
        mov z, pins
told:   do 1 { p: c0 }
        bset z, 0, over
        add y, 1
        jmp change
over:   push 1, y
        jmp next

reset:  pin uo0, high
        do 1 { now: ; p: }
        do 1 { p: c1 ; p: }
        do 1 { p: c0 ; p: }
        pin uo0, low
        mov y, 4
        jmp read

# sends z bits of x
send:   mov io, x
        do 1 { p: c0 ; p: put }
        do 1 { p: c1 ; p: }
        shr x, 1
        dec z, send
        jr q
