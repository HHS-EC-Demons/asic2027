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
        do 1 { now: ; p: c1 }
        do 1 { p: d0 }          # start, io falls while clk is high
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
        jal q, read
        pin uo0, high           # a card may have more to give, this ends it
        do 1 { p: ; p: }
        pin uo0, low
        jmp next

change: mov p, 2*STEP
cycle:  do 1 { p: get c1 ; p: c0 }
        bset io, 0, over
        add y, 1
        jmp cycle
over:   mov p, STEP
        push 1, y
        jmp next

reset:  pin uo0, high
        do 1 { now: ; p: }
        do 1 { p: c1 ; p: }
        do 1 { p: c0 ; p: }
        pin uo0, low
        mov y, 4
        jal q, read
        jmp next

# sends z bits of x
send:   mov io, x
        do 1 { p: c0 ; p: put }
        do 1 { p: c1 ; p: }
        shr x, 1
        dec z, send
        jr q

# puts y bytes in queue 1
read:   mov p, 2*STEP
byte:   do 8 { p: get c1 ; p: c0 }
        push 1, io
        dec y, byte
        mov p, STEP
        jr q
