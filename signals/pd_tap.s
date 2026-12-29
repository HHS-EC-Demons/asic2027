# usb power delivery listener on uio0, bmc at 300 kbit/s, drives nothing
# queue 1 gives 0x100 before a message, then its bytes with a checksum last
.equ HALF 100           # clocks in half a bit
.equ NIB 0              # 4 bits for each 5 bit symbol
.word NIB 0 0 0 0 0 0 0 0 0 1 4 5 0 0 6 7 0 0 8 9 2 3 10 11 0 0 12 13 14 15 0 0

        wire in=uio0 ck=uio0
        mov p, HALF*3/2
        mov q, HALF*2           # no edge for this long after a bit ends a message
        mov h, hear
hear:   mode lsb nrzi           # a bit starts with an edge, a 1 has another one inside
        do 1 { edge: get }
        mov y, io               # a word left there makes next one late
        mode lsb nrzi limit
        mov x, 0xffff
look:   do 1 { p: ; edge: get } # skips an edge inside a bit, a 0 differs from last level
        mov y, io
        shl y, 15
        shr x, 1
        or x, y
        shr y, x, 11
        bne y, 24, look         # no preamble holds 0 0 0 1 1, so a message starts here, even after a broken preamble
        do 15 { p: ; edge: get }
        mov y, io               # which partner a message is for
        mov y, 0x100
        push 1, y
two:    do 10 { p: ; edge: get }
        mov y, io
        and z, y, 31
        ld x, [z+NIB]
        shr z, y, 5
        ld y, [z+NIB]
        shl y, 4
        or x, y
        push 1, x
        jmp two
