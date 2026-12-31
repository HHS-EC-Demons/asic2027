# records uio0 to uio3 until a moment a host has chosen and stops there, so this host reads its last 511 words in peace
# queue 0 has how many times 50000 clocks pass, how many more, and 1 if a look away marks each 50000 clocks of a slow line
        pull x, 0
        pull q, 0
        pull y, 0
        mov p, 50000
        mark uio0
        do 1 { now: }
more:   do 1 { p: }
        beq y, 0, less
        mark ui0                # wires nobody moves
        mark uio0
less:   sub x, x, 1
        bne x, 0, more
        do 1 { q: }
        mark ui0
        halt
