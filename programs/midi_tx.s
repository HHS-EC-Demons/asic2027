# midi sender on uo0, 31250 baud, takes words in same form as midi_rx gives
# a status byte equal to last one is left out
.equ BIT 1920

        wire out=uo0
        mode lsb
        mov p, BIT-1
        do 1 { now: d1 }
        mov y, 0                # running status
loop:   pull x, 0
        st x, [my]
        shr q, x, 8
        pull x, 0
        st x, [my+1]
        mov x, q
        blt q, 0xf8, check
        jal z, send             # clock and its kind leave running status alone
        jmp loop
check:  xor y, q
        beq y, 0, same
        jal z, send
same:   mov y, q
        bge q, 0xf6, end
        ld x, [my]
        jal z, send
        beq q, 0xf2, two        # which kinds take two data bytes
        bge q, 0xf0, end
        bge q, 0xe0, two
        bge q, 0xc0, end
two:    ld x, [my+1]
        jal z, send
end:    blt q, 0xf1, loop
        mov y, 0
        jmp loop

send:   and x, 0xff
        shl x, 1
        or x, 0x200
        mov io, x
        do 10 { now: put ; p: }
        jr z
