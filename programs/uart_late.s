# uart receiver for an unknown rate and polarity, start this while its wire rests
# round one tries 8 normal rates, and if all fail round two tries 8 inverted ones
# round two replays a recording 8 times faster, so bytes sent during round one still arrive
.equ RATES 0
.word RATES 65 130 260 521 1042 1563 3125 6250   # clocks per bit

        mov y, 0
        mark ui0                # record ui0 to ui3 from here
        wire in=tape0 ck=tape0
        mode lsb tape
        mov h, again
start:  do 1 { now: is1 }       # a uart rests high, so a low wire skips round one
        fork 8
        add z, x, RATES
        ld p, [z]
        shr p, 1                # half a bit
        shr q, p, 1             # quarter of a bit
        mov z, 0
look:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        st io, [my+z]           # keep bytes in a private page while rivals live
        add z, 1
        claim z < 16
        bclr stat, 4, look      # bit 4 is set once no rival is left
        push 1, y               # round that fits
        shl y, id, 4
        add y, 256              # where this page sits in shared memory
        spawn dump
        mov h, next
next:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        push 2, io
        jmp next

again:  bset y, 0, over
        mov y, 1
        mode lsb tape inv_in inv_ck
        rewind 8
        jmp start
over:   mov y, 0                # neither round fits, listen afresh
        mark ui0
        mode lsb tape
        jmp start

dump:   mode
        push 1, p               # half a bit in clocks, then kept bytes, then new ones
        mov x, z
        mov z, y
old:    ld y, [z]
        push 1, y
        add z, 1
        dec x, old
new:    pull x, 2
        push 1, x
        jmp new
