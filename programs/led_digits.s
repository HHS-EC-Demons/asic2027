# four digits of a 7 segment display, segments a to g and dot on uio0 to uio7, digits uo0 to uo3 lit while low
# data words 0 to 3 hold what each digit shows, 0 to 15 and 16 more for a dot, a host may change these at any time
.equ SHOW 60000         # 1 ms from digit to digit, so 250 pictures a second
.equ STEP 60            # 1 us from segment to segment, all digits are dark meanwhile
.equ FONT 16
.word FONT 0x3f 0x06 0x5b 0x4f 0x66 0x6d 0x7d 0x07 0x7f 0x6f 0x77 0x7c 0x39 0x5e 0x79 0x71

        pin uo0, high
        pin uo1, high
        pin uo2, high
        pin uo3, high
        mode lsb
        mov p, SHOW-9*STEP
        mov q, STEP
        mov z, 0                # number of a digit
        do 1 { now: }
digit:  st z, [my]
        ld x, [z]
        and z, x, 15
        ld y, [z+FONT]
        bclr x, 4, plain
        or y, 128
plain:  mov x, 0x3ff            # no in, no ck, out on uio0
seg:    mov pins, x
        mov io, y
        do 1 { q: put }
        shr y, 1
        add x, 0x400
        bclr x, 13, seg         # after uio7 comes uo0
        ld z, [my]
        shl y, z, 10
        add x, y
        mov pins, x
        do 1 { q: d0 }
        do 1 { p: d1 }
        add z, 1
        and z, 3
        jmp digit
