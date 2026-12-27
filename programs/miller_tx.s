# miller sender on uo0, high between frames
# modified code of iso 14443 a has a short pause for each mark, plain code flips uo0 instead
# queue 0 takes a byte plus 0x900, sent low bit first with odd parity
# a last byte takes 0xa00, or 0x800 for a short frame of 7 bits with no parity
.equ HALF 283           # half a bit, 4.72 us
.equ PAUSE 150          # 2.5 us
.equ PLAIN 0            # 1 for plain code

        wire out=uo0 ck=uo0     # ck ends each pause
        mov x, PLAIN
        beq x, 0, ready
        wire out=uo0
        mode nrzi
ready:  mov p, HALF-PAUSE
        mov q, PAUSE
        do 1 { now: d1 }
loop:   pull y, 0
        mov io, 2               # a frame starts with a 0
        do 2 now { p: putn ; q: c1 }
        mov x, 0                # bit 0 is last bit
        jmp byte
next:   pull y, 0
byte:   st y, [my+0]
        par z, y, 0xff
        xor z, 1
        shl z, 9
        or x, z
        and z, y, 0xff
        shl z, 1
        or x, z
        shr z, y, 8             # bits to send, a 0 ends a frame
bit:    mov y, 1                # a 1 has its mark half way
        bset x, 1, send
        mov y, 0                # a 0 after a 1 has none
        bset x, 0, send
        mov y, 2                # any other 0 has one at its start
send:   mov io, y
        shr p, z, 3             # a bit is 566.4 clocks, so 2 bits of 9 get 2 more
        add p, HALF-PAUSE
        do 2 { p: putn ; q: c1 }
        shr x, 1
        dec z, bit
        ld y, [my+0]
        shr y, 8
        beq y, 9, next
        do 4 { p: ; q: }
        jmp loop
