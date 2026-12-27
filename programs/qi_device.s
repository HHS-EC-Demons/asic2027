# qi device which gets power, its messages to a charger on uo0, a load switch turns them into a load
# queue 0 takes a header and its message, whose length follows from this header
# preamble, start bits, parity, stop bits and checksum come from our chip
.equ HALF 15000         # half a bit, 250 us
.equ LEAD 11            # ones in a preamble, up to 16

        wire out=uo0
        mode nrzi lsb           # a 0 keeps its level half way, a 1 flips
        mov p, HALF
        do 1 { now: d1 }
loop:   pull x, 0
        mov y, 1
        blt x, 0x20, known
        shr y, x, 4
        blt x, 0x80, known
        shr y, x, 3
        sub y, 8
        blt x, 0xe0, known
        shr y, x, 2
        sub y, 36
known:  add y, 1                # bytes with header
        mov z, 0
        mov io, 0xffff
        do LEAD now { p: dflip ; p: putn }
next:   xor z, x
        jal q, send
        dec y, more
        mov x, z
        jal q, send
        do 1 { p: dflip }       # end of last bit
        do 16 { p: }
        jmp loop
more:   pull x, 0
        jmp next

send:   par p, x, 0xff
        xor p, 3                # odd parity, then a stop bit of 1
        shl p, 9
        shl x, 1
        or io, x, p
        mov p, HALF
        do 11 { p: dflip ; p: putn }
        jr q
