# hd44780 display over 4 data wires, e uio0, rs uio1, rw uio2, d4 to d7 on uio4 to uio7
# wakes a display up in 4 bit form, then queue 0 takes commands, or text when 0x100 is added
# 0x200 reads busy flag and address into queue 1, and 0x300 reads text back
.equ POWER 40           # milliseconds before first command
.equ HIGH 30            # clocks e stays high

        pin uio0, low
        pin uio1, low
        pin uio2, low
        mov q, POWER
        jal x, rest
        mov y, 0x30
        jal z, nibble
        mov q, 5
        jal x, rest
        mov y, 0x30
        jal z, nibble
        mov q, 1
        jal x, rest
        mov y, 0x30
        jal z, nibble
        mov q, 1
        jal x, rest
        mov y, 0x20
        jal z, nibble
        mov q, 1
        jal x, rest

next:   pull x, 0
busy:   jal z, fetch
        bset y, 7, busy
        bset x, 9, read
        bclr x, 8, send
        pin uio1, high
send:   mov y, x
        jal z, nibble
        shl y, x, 4
        jal z, nibble
        pin uio1, low
        jmp next
read:   bclr x, 8, take
        pin uio1, high
        jal z, fetch
take:   push 1, y
        pin uio1, low
        jmp next
