# wiegand 26 receiver, data 0 on ui0 and data 1 on ui1, both idle high
# queue 1 gives facility code, then card number
# or only 0x100 for bad parity, or 0x200 for a wrong number of bits
.equ TICK 300           # looks at both wires every 5 us
.equ QUIET 5000         # looks without a pulse that end a card, 25 ms

        mov p, TICK
card:   mov z, 0
wait:   mov q, QUIET
look:   do 1 { p: }
        mov x, pins
        and x, 0x300
        bne x, 0x300, pulse
        beq z, 0, look
        dec q, look
        bne z, 26, short
        ld x, [my+0]
        par z, x, 0x1fff
        bne z, 0, wrong
        par z, y, 0x1fff
        beq z, 0, wrong
        shl z, x, 12
        shr x, 4
        and x, 0xff
        push 1, x
        shr y, 1
        and y, 0xfff
        or y, z
        push 1, y
        jmp again
wrong:  mov x, 0x100
        jmp tell
short:  mov x, 0x200
tell:   push 1, x
again:  do 1 { now: }
        jmp card

pulse:  mov q, x
        do 1 { p: }
        mov x, pins
        and x, 0x300
        sub q, x
        bne q, 0, wait          # shorter than 5 us is noise
        beq x, 0, both
        shl y, 1
        bset x, 9, zero
        or y, 1
zero:   add z, 1
        bne z, 13, hold
        st y, [my+0]
hold:   do 1 { p: }
        mov x, pins
        and x, 0x300
        bne x, 0x300, hold
        jmp wait
both:   mov z, 64               # both wires low is a cable fault
        jmp hold
