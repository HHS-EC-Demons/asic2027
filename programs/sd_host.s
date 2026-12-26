# sd card host over spi, cs uio0, mosi uio1, miso uio2, sck uio3
# wakes a card at 400 kHz, then queue 0 takes a block number, low word first
# its 512 bytes land in data words 256 to 511 and queue 1 gives a result
# 0 done, 1 wrong check word, 2 no data, 3 no card, or 0x100 plus an error a card gave
# needs polynomial 0 set to 0x8408 for data and polynomial 1 set to 0x48 for commands
.equ HALF 4
.equ SLOW 75
.equ CMD 0              # command byte, then high and low word of its argument
.equ HIGH 1
.equ LOW 2
.equ BLOCKS 3           # 1 when a card counts in blocks, 0 in bytes
.equ BLOCK 256
.word CMD 0 0 0 0 0 0

        wire in=uio2 ck=uio3 out=uio1
        mov p, SLOW
        pin uio0, high
        do 1 { now: d1 c0 }
        mov q, 10
first:  do 8 { p: c1 ; p: c0 }          # card needs 74 clocks before select falls
        dec q, first

        mov x, 0x40                     # go idle
        jal z, plain
        bne y, 0x01, dead
        mov x, 0x48                     # voltage check
        st x, [CMD]
        mov x, 0x1aa
        st x, [LOW]
        jal z, ask
        bne y, 0x01, dead
        jal z, tail
        beq y, 0x1aa, wake
dead:   mov y, 3
        push 1, y
        halt
wake:   mov x, 0x7b                     # check words on
        st x, [CMD]
        mov x, 1
        st x, [LOW]
        jal z, ask
        jal z, end
again:  mov x, 0x77                     # next command is of another set
        jal z, plain
        mov x, 0x69                     # start up
        st x, [CMD]
        mov x, 0x4000
        st x, [HIGH]
        jal z, ask
        jal z, end
        beq y, 0x01, again
        bne y, 0, dead
        mov x, 0x7a                     # read operating conditions
        st x, [CMD]
        st zero, [HIGH]
        jal z, ask
        do 16 { p: c1 ; p: get c0 }
        mov y, io
        shr y, 14
        and y, 1
        st y, [BLOCKS]
        do 16 { p: c1 ; p: c0 }
        jal z, end
        mov p, HALF
        mov y, 0
give:   push 1, y

        pull y, 0
        pull x, 0
        ld z, [BLOCKS]
        bne z, 0, read
        shl x, 9
        shr z, y, 7
        or x, z
        shl y, 9
read:   st x, [HIGH]
        st y, [LOW]
        mov x, 0x51
        st x, [CMD]
        jal z, ask
        bne y, 0, refuse
        mov q, 50000
token:  do 1 { now: ; p: }
        do 8 now { p: c1 ; p: get c0 }
        mov y, io
        bne y, 0xff, begin
        dec q, token
none:   jal z, end
        mov y, 2
        jmp give
refuse: jal z, end
        or y, 0x100
        jmp give
begin:  bne y, 0xfe, none
        mov x, 0
        mov y, 0                        # a crc runs through y as well
        mov z, 0
        do 1 { now: ; p: }
        do 16 stream now { p: c1 ; p: get c0 }
word:   mov q, io
        st q, [z+BLOCK]
        rev q, q, 16
        crc q, 8, slot0
        shr q, 8
        crc q, 8, slot0
        add z, 1
        bne z, 256, word
        rev y, io, 16
        idle
        do 1 { now: c0 }
        sub y, x
        jal z, end
        beq y, 0, give
        mov y, 1
        jmp give

# sends command x with argument 0 and ends its frame
plain:  st x, [CMD]
        st zero, [HIGH]
        st zero, [LOW]
        st z, [5]
        jal z, ask
        ld z, [5]
end:    pin uio0, high
        do 1 { now: ; p: }
        do 8 now { p: c1 ; p: c0 }
        jr z

# reads 4 bytes after a response, keeps last 2 in y
tail:   do 16 { p: c1 ; p: c0 }
        do 16 { p: c1 ; p: get c0 }
        mov y, io
        jmp end

# sends a command, y is its first response byte, 0xff for none
ask:    st z, [4]
        mov x, 0
        mov y, 0
        ld q, [CMD]
        rev q, q, 8
        crc q, 8, slot1
        ld q, [HIGH]
        rev q, q, 16
        crc q, 8, slot1
        shr q, 8
        crc q, 8, slot1
        ld q, [LOW]
        rev q, q, 16
        crc q, 8, slot1
        shr q, 8
        crc q, 8, slot1
        rev x, x, 7
        shl x, 1
        or x, 1
        pin uio0, low
        do 1 { now: ; p: }
        do 8 now { p: c1 ; p: c0 }
        ld io, [CMD]
        do 8 now { p: put c0 ; p: c1 }
        do 1 { now: ; p: }
        ld io, [HIGH]
        do 16 now { p: put c0 ; p: c1 }
        do 1 { now: ; p: }
        ld io, [LOW]
        do 16 now { p: put c0 ; p: c1 }
        do 1 { now: ; p: }
        mov io, x
        do 8 now { p: put c0 ; p: c1 }
        do 1 { now: ; p: d1 c0 }
        mov x, 10
resp:   do 1 { now: ; p: }
        do 8 now { p: c1 ; p: get c0 }
        mov y, io
        bclr y, 7, got
        dec x, resp
got:    ld z, [4]
        jr z
