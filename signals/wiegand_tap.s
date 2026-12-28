# wiegand listener for cards of any length, data 0 on ui0 and data 1 on ui1, both idle high, drives neither
# queue 1 gives each bit as 1 or 2 for a 0, then 0x100 and how many bits came
.equ TICK 300           # looks at both wires every 5 us
.equ QUIET 5000         # looks without a pulse that end a card, 25 ms

        mov p, TICK
card:   do 1 { now: }
        mov z, 0
wait:   mov q, QUIET
look:   do 1 { p: }
        mov x, pins
        and x, 0x300
        bne x, 0x300, pulse
        beq z, 0, look
        dec q, look
        or z, 0x100
        push 1, z
        jmp card
pulse:  mov q, x
        do 1 { p: }
        mov x, pins
        and x, 0x300
        sub q, x
        bne q, 0, wait          # shorter than 5 us is noise
        shr x, 8
        push 1, x
        add z, 1
hold:   do 1 { p: }
        mov x, pins
        and x, 0x300
        bne x, 0x300, hold
        jmp wait
