# em4100 tag listener on ui0, behind a demodulator, a 1 is low then high, drives nothing
# queue 1 gives a number as two digits, four and four, then 0x100 if parities are right
# or 0x200 after a wrong parity or a frame cut short
# two copies guess whether a first edge is in middle of a bit, so a first tag counts too
.equ BIT 30720          # 64 cycles of a 125 kHz field, tags with 32 or 16 have less

        wire in=ui0 ck=ui0
hunt:   mov h, hunt
        mode inv_in
        do 1 { edge: get }      # get takes level before an edge
        mov y, io
        mode inv_in limit
        mov p, BIT*3/4
        fork 2
        beq x, 0, middle
        mov q, BIT*3/4
        do 1 { edge: get }
        mov y, io
middle: mov x, y
        mov q, BIT/2
seek:   do 1 { p: ; edge: get } # skip an edge between bits
        shl x, 1
        or x, io
        and x, 0x1ff
        bne x, 0x1ff, seek      # only a start has nine ones
        mov h, cut
        mov y, 0                # parity of columns, and bit 8 set by a wrong row
        mov z, 10
        st y, [my+0]
row:    do 5 { p: ; edge: get }
        mov x, io
        par q, x, 31
        shl q, 8
        or y, q
        shr x, 1
        xor y, x
        ld q, [my+0]
        shl q, 4
        or q, x
        st q, [my+0]
        sub z, 1
        and x, z, 3
        bne x, 0, same
        push 1, q
same:   mov q, BIT/2
        bne z, 0, row
        do 5 { p: ; edge: get }
        mov x, io
        shl y, 1
        xor x, y                # stop bit is a 0
        mov y, 0x100
        beq x, 0, tell
        mov y, 0x200
tell:   push 1, y
        mov h, hunt
        mov x, 0
        jmp seek
cut:    mov x, 0x200
        push 1, x
        jmp hunt
