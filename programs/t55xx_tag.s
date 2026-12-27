# t5577 tag, ui0 is a square wave from its coil which stops in each gap, uo0 low puts a load on this coil
# data words 0 to 15 hold blocks 0 to 7, high half first, block 0 has rate, last block and password bit
# a 1 is low then high, block 7 may be a password, each block can be locked
.equ GAP 1440           # clocks without an edge that make a gap, 3 cycles
.equ STORE 700          # cycles to store a block, 5.6 ms
.equ BLOCK 0
.word BLOCK 0x0014 0x8040 0xff80 0 0 0 0 0 0 0 0 0 0 0 0 0
.equ RATE 16            # cycles in half a bit, less one
.word RATE 3 7 15 19 24 31 49 63
.equ LOCK 24            # a bit for each block
.word LOCK 0
.equ FIRST 5            # private words, 0 to 4 take bits of a command
.equ LAST 6
.equ HALF 7

        wire ck=ui0 out=uo0
all:    ld y, [BLOCK+1]         # blocks 1 to a last one
        shr y, 4
        and y, 14
        mov z, 2
        bne y, 0, read
        mov z, 0
read:   add y, 2
        st y, [my+LAST]
        st z, [my+FIRST]
        ld z, [BLOCK]
        shr z, 2
        and z, 7
        ld y, [z+RATE]
        st y, [my+HALF]
        mov h, stop
        mov q, GAP
        mode limit
        do 1 { now: d1 }
again:  ld z, [my+FIRST]
word:   ld x, [z+BLOCK]
        mov p, 16
bit:    shr io, x, 15
        ld y, [my+HALF]
        do 1 { rise: putn }
one:    do 1 { rise: }
        dec y, one
        shr io, x, 15
        ld y, [my+HALF]
        do 1 { rise: put }
two:    do 1 { rise: }
        dec y, two
        shl x, 1
        dec p, bit
        add z, 1
        ld y, [my+LAST]
        sub y, z
        bne y, 0, word
        jmp again

stop:   do 1 { now: d1 }        # first gap of a command
        mov y, 0
back:   mode
        do 1 { rise: }          # field is back
        mode limit
        mov h, gap
        mov x, 1
count:  do 1 { rise: }
        add x, 1
        bne x, 64, count
        jmp done                # no gap for so long
gap:    shr x, 4                # 16 to 31 cycles are a 0, 48 to 63 a 1
        bclr x, 0, all
        shr x, 1
        shr z, y, 4
        ld p, [my+z]
        shl p, 1
        or p, x
        st p, [my+z]
        add y, 1
        blt y, 71, back
        jmp all

done:   and x, y, 15            # commands have 6, 38 or 70 bits
        bne x, 6, all
        shr z, y, 4
        ld x, [my+z]
        shl x, 10               # last bits go to top of their word
        st x, [my+z]
        shr p, x, 10
        and p, 7                # block number
        mov z, 0                # word with a lock bit and first data
        ld x, [my+0]
        shr x, 14
        bne x, 2, all           # opcode
        ld x, [BLOCK+1]
        bclr x, 4, open
        blt y, 38, all
        ld x, [my+0]            # 32 bits after an opcode are a password
        shl x, 2
        ld q, [my+1]
        shr q, 14
        or x, q
        ld q, [BLOCK+14]
        xor x, q
        bne x, 0, all
        ld x, [my+1]
        shl x, 2
        ld q, [my+2]
        shr q, 14
        or x, q
        ld q, [BLOCK+15]
        xor x, q
        bne x, 0, all
        mov z, 2
        sub y, 32
open:   ld x, [my+z]
        beq y, 38, write
        bne y, 6, all
        bset x, 13, all
        jmp only
write:  ld y, [LOCK]
        shr q, y, p
        bset q, 0, all
        bclr x, 13, free
        mov q, 1
        shl q, p
        or y, q
        st y, [LOCK]
free:   shl x, 3
        ld y, [my+z+1]
        shr q, y, 13
        or x, q
        shl y, 3
        ld q, [my+z+2]
        shr q, 13
        or y, q
        shl z, p, 1
        st x, [z+BLOCK]
        st y, [z+BLOCK+1]
        mov q, GAP
        mov h, stop
        do 1 { now: }
        mov x, STORE
store:  do 1 { rise: }
        dec x, store
only:   shl z, p, 1             # send this block again and again
        mov y, z
        jmp read
