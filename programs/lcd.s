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

# puts bits 7 to 4 of y on d7 to d4, then pulses e
nibble: shr y, 4
        wire out=uio4
        mov io, y
        do 1 { now: put }
        shr y, 1
        wire out=uio5
        mov io, y
        do 1 { now: put }
        shr y, 1
        wire out=uio6
        mov io, y
        do 1 { now: put }
        shr y, 1
        wire out=uio7
        mov io, y
        do 1 { now: put }
        wire ck=uio0
        mov p, HIGH
        do 1 { p: c1 ; p: c0 }
        do 1 { p: }
        jr z

# reads a byte into y, high half first
fetch:  wire out=uio4
        do 1 { now: dz }
        wire out=uio5
        do 1 { now: dz }
        wire out=uio6
        do 1 { now: dz }
        wire out=uio7
        do 1 { now: dz }
        pin uio2, high
        wire ck=uio0
        mov p, HIGH
        do 1 { now: ; p: c1 }
        do 1 { p: }
        mov y, pins
        and y, 0xf0
        do 1 { now: c0 ; p: }
        do 1 { p: c1 ; p: }
        mov q, pins
        and q, 0xf0
        shr q, 4
        or y, q
        do 1 { now: c0 ; p: }
        pin uio2, low
        jr z

# waits q milliseconds
rest:   mov p, 60000
        do 1 { now: }
tick:   do 1 { p: }
        dec q, tick
        jr x
