# one 16 bit link of a spi daisy chain, mode 0, cs uio0, data in uio1, data out uio2, sck uio3
# bits leave 16 clocks after they came, and select rising gives last 16 bits to queue 1

        mov x, 0
        mov y, 0
start:  guard off
        mov h, start
        wire in=uio1 ck=uio0 out=uio2
        do 1 { fall: }
        wire in=uio1 ck=uio3 out=uio2
        mov io, y
        do 8 stream now { fall: put ; rise: get }
        mov io, x
        guard uio0 high
        mov h, latch
next:   mov z, io               # each byte in goes out two bytes later
        mov y, x
        mov x, z
        mov io, z
        jmp next
latch:  shl z, y, 8
        or z, x
        push 1, z
        jmp start
