# midi receiver on ui0, 31250 baud, joins bytes into messages and follows running status
# queue 1 gives two words per message, status << 8 | first data byte, then second data byte or 0
# each byte of a system exclusive message comes as 0xf0 << 8 | byte, and 0xf700 ends it
.equ BIT 1920

        wire in=ui0 ck=ui0
        mode lsb
        mov p, BIT
        mov q, BIT/2
        mov y, 0                # running status
        mov z, 0                # first data byte, with bit 8 set
        mov h, drop
loop:   do 1 { fall: ; q: is0 }
        do 8 { p: get }
        do 1 { p: is1 }
        mov x, io
        bclr x, 7, data
        bge x, 0xf8, alone      # clock and its kind cut in without ending anything
        mov y, x
        mov z, 0
        blt x, 0xf4, loop
        mov y, 0
        blt x, 0xf6, loop       # 0xf4 and 0xf5 mean nothing
alone:  shl x, 8
        push 1, x
        push 1, zero
        jmp loop
data:   beq y, 0, loop
        bne z, 0, pair
        beq y, 0xf2, first      # which kinds take two data bytes
        bge y, 0xf0, one
        bge y, 0xe0, first
        bge y, 0xc0, one
first:  or z, x, 0x100
        jmp loop
one:    mov z, x
        mov x, 0
pair:   and z, 0x7f
        shl q, y, 8
        or q, z
        push 1, q
        push 1, x
        mov q, BIT/2
        mov z, 0
        blt y, 0xf1, loop       # system messages leave no running status
        mov y, 0
        jmp loop
drop:   idle
        jmp loop
