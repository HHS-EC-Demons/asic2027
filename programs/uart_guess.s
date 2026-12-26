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
        shr q, p, 2             # eighth of a bit
        mov z, 0
look:   do 1 { fall: ; q: is0 } # a slow guess meets fast bits here and fails soon
        do 5 { q: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        st io, [my+z]           # keep bytes in a private page while rivals live
        add z, 1
        claim z < 16
        bclr stat, 4, look      # bit 4 is set once no rival is left
        shl y, id, 4
        add y, 256              # where this page sits in shared memory
        spawn dump
        mov h, next
next:   do 1 { fall: ; q: is0 }
        do 5 { q: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        push 2, io
        jmp next

dump:   push 1, p               # half a bit in clocks, then kept bytes, then new ones
        mov x, z
        mov z, y
old:    ld y, [z]
        push 1, y
        add z, 1
        dec x, old
new:    pull x, 2
        push 1, x
        jmp new
