# dcf77 time signal on uo0, high for 100 or 200 ms at start of each second but last one of a minute
# queue 0 takes six words for each minute, low bits go first, and our chip adds three parities
# seconds 0 to 15, then 16 to 19, minutes, hours
# day plus 64 times weekday, month plus 32 times year, all in bcd
.equ TICK 60000         # 1 ms
.equ TENTH 100          # ticks in 100 ms

        wire out=uo0
        mov p, TICK
        do 1 { now: d0 }
minute: pull x, 0
        mov z, 16
        do 1 { now: }
        jal q, send
        pull x, 0
        or x, 0x10              # second 20 is always a 1
        mov z, 5
        jal q, send
        pull x, 0
        par y, x, 0x7f
        shl y, 7
        or x, y
        mov z, 8
        jal q, send
        pull x, 0
        par y, x, 0x3f
        shl y, 6
        or x, y
        mov z, 7
        jal q, send
        pull x, 0
        par y, x, 0x1ff
        st y, [my+0]
        mov z, 9
        jal q, send
        pull x, 0
        par y, x, 0x1fff
        shl y, 13
        xor x, y
        ld y, [my+0]
        shl y, 13
        xor x, y
        mov z, 14
        jal q, send
        mov y, 10*TENTH
last:   do 1 { p: }
        dec y, last
        jmp minute

send:   do 1 { p: d1 }          # z seconds from low bits of x
        mov y, TENTH-1
        bclr x, 0, on
        mov y, 2*TENTH-1
on:     do 1 { p: }
        dec y, on
        do 1 { p: d0 }
        mov y, 9*TENTH-1
        bclr x, 0, off
        mov y, 8*TENTH-1
off:    do 1 { p: }
        dec y, off
        shr x, 1
        dec z, send
        jr q
