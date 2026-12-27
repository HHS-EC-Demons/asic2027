# sd card host in sd mode, dat0 to dat3 uio0 to uio3, cmd uio4, clk uio5, pull ups on all but clk
# queue 0 takes a command in 3 words, its 40 bits with high one first, then 8 bits for what follows
# low 4 of these count words in an answer, 0, 3 or 9, and 0x10 looks at its check bits
# 0x20 reads a block, 0x40 writes one, 0x80 waits while a card is busy
# queue 1 gives words of an answer, then 0x8000 when all went well
# 0x8001 no answer, 0x8002 wrong check bits, 0x8003 nothing on dat0, 0x8004 wrong data, 0x8005 busy for too long
# or 0x8010 plus 4 bits a card gave after a block, where 5 is good
# 0x8000 plus half of clk in queue 0 sets its speed, 3 or more, and 0x4000 more picks 4 data wires
# a block is in data words 256 to 511, each with 16 bits of one wire, first one low, and 4 wires take turns
# needs polynomial 0 set to 0x8408 for data and polynomial 1 set to 0x48 for commands
.equ HALF 75            # 400 khz until a host sets another
.equ TRIES 0            # 65536 clocks, 24 ms at 10 mhz
.equ LONG 12            # times these for a first bit of data and for an end of busy
.equ BLOCK 256
.equ SET 0
.equ MID 1
.equ HOW 2
.equ BAD 3
.word SET HALF

        wire in=uio4 ck=uio5 out=uio4
        mov p, HALF
        do 1 { now: dz c0 }
        mov q, 5
first:  do 16 { p: c1 ; p: c0 }         # a card needs 74 clocks to wake
        dec q, first
main:   pull q, 0
        bclr q, 15, cmd
        st q, [SET]
        and p, q, 0x3ff
        jmp main

cmd:    pull x, 0
        st x, [MID]
        pull x, 0
        st x, [HOW]
        wire in=uio4 ck=uio5 out=uio4
        mov x, 0                        # check bits, and crc needs y at 0
        mov y, 0
        mov io, q
        do 16 stream now { p: put c0 ; p: c1 }
        jal z, sum
        ld q, [MID]
        mov io, q
        jal z, sum
        ld q, [HOW]
        rev q, q, 16
        crc q, 8, slot1
        rev x, x, 7
        shl x, 1
        or x, 1
        ld q, [HOW]
        and q, 0xff00
        or io, x, q
        sync
        do 1 { now: ; p: dz c0 }

        ld z, [HOW]
        and z, 15
        beq z, 0, data
        mov y, 1
        mov x, 1
        mov q, 64
        jal z, look
        mov y, 0
        mov x, 0
        ld z, [HOW]
        and z, 15
        do 1 { now: ; p: }
        do 15 now { p: c1 ; p: get c0 }
        jmp part
more:   do 1 { now: ; p: }
        do 16 now { p: c1 ; p: get c0 }
part:   mov q, io
        push 1, q
        rev q, q, 16
        crc q, 8, slot1
        shr q, 8
        crc q, 8, slot1
        dec z, more
        ld z, [HOW]
        bclr z, 4, data
        mov y, 2
        bne x, 0x48, over               # an end bit goes through crc as well

data:   ld z, [HOW]
        and x, z, 0x60
        beq x, 0, busy
        wire in=uio0 ck=uio5
        bset z, 6, gap
        mov y, 3
        mov x, LONG
        mov q, TRIES
        jal z, look
        jmp fan
gap:    do 1 { now: ; p: }
        do 8 now { p: c1 ; p: c0 }      # a card needs 2 clocks before a block
fan:    st zero, [BAD]
        ld q, [SET]
        mov p, 1
        mov z, BLOCK
        bclr q, 14, each
        mov p, 4
        mov z, BLOCK+3
each:   and x, z, 3
        shl q, x, 10
        or q, x
        or pins, q, 5 << 5              # in and out uio number x, ck uio5
        spawn lane
        sub z, 1
        bge z, BLOCK, each
        wire in=uio0 ck=uio5
        ld q, [SET]
        and p, q, 0x3ff
        mov x, 64
        bset q, 14, four
        mov x, 256
four:   mov q, 200
        do 1 { now: ; q: }              # lanes get ready
        do 16 stream now { p: c1 ; p: c0 put }
run:    mov io, x                       # 16 more clocks
        dec x, run
        sync
        do 1 { now: ; q: }
        ld z, [HOW]
        bset z, 6, wrote
        mov y, 4
        ld x, [BAD]
        beq x, 0, fine
        jmp over
wrote:  do 2 now { p: c1 ; p: c0 }      # last check bit and an end bit
        mov y, 3
        mov x, 1
        mov q, 64
        jal z, look
        do 1 { now: ; p: }
        do 4 now { p: c1 ; p: get c0 }
        or y, io, 0x10
        bne y, 0x15, over

busy:   ld z, [HOW]
        bclr z, 7, fine
        wire in=uio0 ck=uio5
        do 1 { now: ; p: }
        do 8 now { p: c1 ; p: c0 }
        mov y, 5
        mov x, LONG
        mov q, TRIES
hold:   do 1 { now: ; p: }
        do 1 now { p: c1 ; p: get c0 }
        bset io, 0, fine
        dec q, hold
        dec x, hold
        jmp over
fine:   mov y, 0
over:   do 1 { now: ; p: }
        do 8 now { p: c1 ; p: c0 }      # a card needs these to finish
        or y, 0x8000
        push 1, y
        jmp main

# 16 bits of q go into check bits x
sum:    rev q, q, 16
        crc q, 8, slot1
        shr q, 8
        crc q, 8, slot1
        jr z

# makes clocks until its wire is low at one of them, and y says what was missing
look:   do 1 { now: ; p: }
        do 1 now { p: c1 ; p: get c0 }
        bset io, 0, high
        jr z
high:   dec q, look
        dec x, look
        jmp over

# one data wire, with words from z on and p between them
lane:   mode lsb
        mov x, 0
        mov y, 0
        ld q, [HOW]
        bset q, 6, give
        do 16 stream { fall: get }
word:   mov q, io
        st q, [z]
check:  crc q, 8, slot0
        shr q, 8
        crc q, 8, slot0
        bset z, 9, last
        add z, p
        bclr z, 9, word
        mov q, io                       # check bits
        jmp check
last:   idle
        beq x, 0, end
        st x, [BAD]
end:    halt

give:   do 1 { now: d0 }                # start bit
        ld io, [z]
        do 16 stream { rise: put }
next:   ld q, [z]
        crc q, 8, slot0
        shr q, 8
        crc q, 8, slot0
        add z, p
        bset z, 9, tail
        ld io, [z]
        jmp next
tail:   mov io, x
        sync
        do 1 { rise: d1 ; rise: dz }
        halt
