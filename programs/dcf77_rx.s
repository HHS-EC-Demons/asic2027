# dcf77 clock on ui0, high for 100 or 200 ms at start of each second but last one of a minute
# queue 1 gives six words for each minute, or only 0x8000 for one with an error
# seconds 0 to 15 in low bits first, then 16 to 19, minutes, hours
# day plus 64 times weekday, month plus 32 times year, all in bcd
.equ TICK 60000         # 1 ms
.equ TENTH 100          # ticks in 100 ms

        wire in=ui0
        mov p, TICK
        do 1 { now: }
find:   mov y, 14*TENTH         # 1.4 s of silence can only be end of a minute
gap:    do 1 { p: get }
        beq io, 1, find
        dec y, gap
minute: do 1 { p: get }         # silence before a minute is no error
        beq io, 0, minute
        mov z, 16
        jal q, hear
        st x, [my+0]
        bset x, 0, bad          # second 0 is always a 0
        mov z, 5
        jal q, hear
        bclr x, 15, bad         # second 20 is always a 1
        shr x, 11
        and x, 15
        st x, [my+1]
        mov z, 8
        jal q, hear
        par y, x, 0xff00        # each parity makes an even count of ones
        bne y, 0, bad
        shr x, 8
        and x, 0x7f
        st x, [my+2]
        mov z, 7
        jal q, hear
        par y, x, 0xfe00
        bne y, 0, bad
        shr x, 9
        and x, 0x3f
        st x, [my+3]
        mov z, 9
        jal q, hear
        shr x, 7
        st x, [my+4]
        mov z, 14
        jal q, hear
        par y, x, 0xfffc
        ld z, [my+4]
        par z, z, 0x1ff
        xor y, z
        bne y, 0, bad
        shr x, 2
        and x, 0x1fff
        st x, [my+5]
        mov y, 14*TENTH
still:  do 1 { p: get }
        beq io, 1, bad          # one second too many
        dec y, still
        mov z, 0
tell:   ld x, [my+z]
        push 1, x
        add z, 1
        bne z, 6, tell
        jmp minute
bad:    mov x, 0x8000
        push 1, x
        jmp find
early:  mov x, 0x8000
        push 1, x
        jmp minute

hear:   mov y, 14*TENTH         # z seconds, first one in lowest of top bits of x
quiet:  do 1 { p: get }
        beq io, 1, pulse
        dec y, quiet
        jmp early
pulse:  mov y, TENTH*3/2-1
held:   do 1 { p: }
        dec y, held
        shr x, 1
        do 1 { p: get }         # after 150 ms
        beq io, 0, low
        or x, 0x8000
low:    do 1 { p: get }
        beq io, 1, low
        dec z, hear
        jr q
