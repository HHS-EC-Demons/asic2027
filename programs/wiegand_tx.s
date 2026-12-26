# wiegand 26 sender, data 0 on uo0 and data 1 on uo1, both idle high
# queue 0 takes a facility code, then a card number
.equ PULSE 3000         # 50 us
.equ SPACE 57000        # 950 us between pulses

        mov p, PULSE
        mov q, SPACE
        wire out=uo1
        do 1 { now: d1 }
        wire out=uo0
        do 1 { now: d1 }
loop:   pull x, 0
        pull y, 0
        shl x, 4
        shr z, y, 12
        or x, z
        par z, x, 0xfff
        shl z, 12
        or x, z                 # even parity, then 12 bits
        and y, 0xfff
        par z, y, 0xfff
        shl y, 1
        or y, z
        xor y, 0x8001           # 12 bits, then odd parity, and a mark for second half
        do 1 { now: }
half:   mov z, 13
bit:    wire out=uo0
        bclr x, 12, send
        wire out=uo1
send:   do 1 { q: d0 ; p: d1 }
        shl x, 1
        dec z, bit
        mov x, y
        mov y, 0
        bset x, 15, half
        do 16 { q: }            # quiet time between cards
        jmp loop
