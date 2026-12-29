# dcf77 listener on ui0, high for 100 or 200 ms at start of each second but last one of a minute
# queue 1 gives six words for each minute, or only 0x8000 for one with an error
# seconds 0 to 15 in low bits first, then 16 to 19, minutes, hours
# day plus 64 times weekday, month plus 32 times year, all in bcd
# a real receiver also gives short pulses, so one below 40 ms counts as silence
.equ TICK 30000         # 0.5 ms
.equ SILENCE 6          # ticks
.equ SECOND 7           # number of a next pulse, over 59 while no minute is known
.equ UNKNOWN 100

        wire in=ui0
        mov p, TICK
        mov z, UNKNOWN
        st z, [my+SECOND]
        do 1 { now: }
rest:   mov y, 0
low:    do 1 { p: get }
        beq io, 1, high
        beq y, 8000, low
        add y, 1
        bne y, 2800, low
        ld z, [my+SECOND]       # only end of a minute is as long
        beq z, UNKNOWN, begin
        jmp minute
begin:  mov z, 0
        st z, [my+SECOND]
        jmp low
high:   st y, [my+SILENCE]
        mov y, 1
held:   do 1 { p: get }
        beq io, 0, fell
        beq y, 8000, held
        add y, 1
        jmp held
fell:   bge y, 80, pulse
        ld z, [my+SILENCE]
        add y, z
        jmp low
pulse:  ld q, [my+SECOND]
        bge q, 59, many
        shr z, q, 4             # 16 pulses in each of four words, first one lowest
        ld x, [my+z]
        shr x, 1
        blt y, 322, short
        or x, 0x8000
short:  st x, [my+z]
        add q, 1
        st q, [my+SECOND]
        jmp rest
many:   beq q, UNKNOWN, rest
        mov q, 60
        st q, [my+SECOND]
        jmp rest

minute: bne z, 59, bad
        ld x, [my]
        bset x, 0, bad          # second 0 is always a 0
        ld x, [my+1]
        bclr x, 4, bad          # second 20 is always a 1
        par z, x, 0x1fe0        # each parity makes an even count of ones
        bne z, 0, bad
        ld q, [my+2]
        par z, x, 0xe000
        par y, q, 0x000f
        xor y, z
        bne y, 0, bad
        ld x, [my+3]
        par z, x, 0xffe0
        par y, q, 0xfff0
        xor y, z
        bne y, 0, bad
        ld x, [my]
        push 1, x
        ld x, [my+1]
        and y, x, 15
        push 1, y
        shr y, x, 5
        and y, 0x7f
        push 1, y
        shr y, x, 13
        shl z, q, 3
        and z, 0x38
        or y, z
        push 1, y
        shr y, q, 4
        and y, 0x1ff
        push 1, y
        shr y, q, 13
        ld x, [my+3]
        shr x, 5
        shl x, 3
        or y, x
        and y, 0x1fff
        push 1, y
        jmp again
bad:    mov x, 0x8000
        push 1, x
again:  mov y, 2800
        jmp begin
