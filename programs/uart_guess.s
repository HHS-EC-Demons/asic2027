# uart receiver for an unknown rate
# 8 copies each try one rate and check each bit twice, last one left owns every byte
.equ RATES 0
.word RATES 65 130 260 521 1042 1563 3125 6250   # clocks per bit

        wire in=ui0 ck=ui0
        mode lsb
        mov h, start
start:  fork 8
        add z, x, RATES
        ld p, [z]
        shr p, 1                # half a bit
        shr q, p, 1             # quarter of a bit
        mov z, 0
look:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 ; p: is1 }
        st io, [my+z]           # keep bytes in a private page while rivals live
        add z, 1
        claim z < 16
        bclr stat, 4, look      # bit 4 is set once no rival is left
        push 1, p
        mov y, z
        mov z, 0
dump:   ld x, [my+z]
        push 1, x
        add z, 1
        dec y, dump
        mov h, next
next:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 ; p: is1 }
        push 1, io
        jmp next
