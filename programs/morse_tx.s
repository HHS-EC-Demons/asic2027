# morse sender on uo0, high while a key is down
# queue 0 takes ascii codes, big or small letters, and a space between words
.equ TICK 60000         # 1 ms
.equ UNIT 60            # ticks in a dot, so 20 words a minute
.equ CODES 0            # from ascii 32 on, first signal in low bit, 1 for a dash, then a 1 above
.word CODES+0 0x01 0 0x52 0 0 0 0 0x5e 0x2d 0x6d 0 0x2a 0x73 0x61 0x6a 0x29
.word CODES+16 0x3f 0x3e 0x3c 0x38 0x30 0x20 0x21 0x23 0x27 0x2f 0x47 0 0 0x31 0 0x4c
.word CODES+32 0x56 0x06 0x11 0x15 0x09 0x02 0x14 0x0b 0x10 0x04 0x1e 0x0d 0x12 0x07 0x05 0x0f
.word CODES+48 0x16 0x1b 0x0a 0x08 0x03 0x0c 0x18 0x0e 0x19 0x1d 0x13 0 0 0 0 0

        wire out=uo0
        mov p, TICK
        do 1 { now: d0 }
loop:   pull z, 0
        blt z, 96, big
        sub z, 32
big:    sub z, 32
        bge z, 64, loop
        ld x, [z+CODES]
        beq x, 0, loop          # nobody has a code for this
        do 1 { now: }
        mov q, 4*UNIT           # 7 dots between words, 3 of them after a letter
        beq x, 1, gap
signal: mov q, UNIT-1
        bclr x, 0, down
        mov q, 3*UNIT-1
down:   do 1 { p: d1 }
        jal y, wait
        do 1 { p: d0 }
        mov q, UNIT-1
        jal y, wait
        shr x, 1
        bne x, 1, signal
        mov q, 2*UNIT
gap:    jal y, wait
        jmp loop

wait:   do 1 { p: }
        dec q, wait
        jr y
