# finds which protocol runs on uio0 to uio3 as identify.s does, then names a digit drawn in 32 bytes
#   round 0 i2c    1 to 4 spi, odd rounds sample on a rise    5 to 7 uart    8 to 10 inverted uart
#   round 32 is a last race, where copy 0 to 9 stands for a digit
# queue 1 gets round and guess, then everything sent since recording began, then 0x8000 and a digit
# a drawing has 16 rows of 16 dots, and comes behind 8 bytes of uart, 2 of i2c or 4 of a spi frame
.equ T0 20
.equ T1 21
.equ T2 22
.equ T3 23
.equ PAIRS 0            # scl sda scl, so a shift by 5 swaps roles
.word PAIRS+0 T0|T1<<5|T0<<10 T0|T2<<5|T0<<10 T0|T3<<5|T0<<10
.word PAIRS+3 T1|T0<<5|T1<<10 T1|T2<<5|T1<<10 T1|T3<<5|T1<<10
.word PAIRS+6 T2|T0<<5|T2<<10 T2|T1<<5|T2<<10 T2|T3<<5|T2<<10
.word PAIRS+9 T3|T0<<5|T3<<10 T3|T1<<5|T3<<10 T3|T2<<5|T3<<10
.equ LINES 12           # select data clock, then again with its other data wire
.word LINES+0 T0|T1<<5|T2<<10 T0|T2<<5|T3<<10 T0|T3<<5|T1<<10
.word LINES+3 T1|T0<<5|T2<<10 T1|T2<<5|T3<<10 T1|T3<<5|T0<<10
.word LINES+6 T2|T0<<5|T1<<10 T2|T1<<5|T3<<10 T2|T3<<5|T0<<10
.word LINES+9 T3|T0<<5|T1<<10 T3|T1<<5|T2<<10 T3|T2<<5|T0<<10
.word LINES+12 T0|T3<<5|T2<<10 T0|T1<<5|T3<<10 T0|T2<<5|T1<<10
.word LINES+15 T1|T3<<5|T2<<10 T1|T0<<5|T3<<10 T1|T2<<5|T0<<10
.word LINES+18 T2|T3<<5|T1<<10 T2|T0<<5|T3<<10 T2|T1<<5|T0<<10
.word LINES+21 T3|T2<<5|T1<<10 T3|T0<<5|T2<<10 T3|T1<<5|T0<<10
.equ QUIET 0x4000       # 0.27 ms of silence ends a guess, so a drawing needs 38400 baud or more
.equ RATES 36           # clocks per bit
.word RATES 65 130 260 521 1042 1563 3125 6250
.equ DOTS 0             # 16 words, tables above are free by then
.equ PINS 44
.word PINS T0|T0<<5 T1|T1<<5 T2|T2<<5 T3|T3<<5
.equ SHAPES 48           # dots of ten digits
.word SHAPES+0 0x0180 0x07e0 0x0ff0 0x1c38 0x1818 0x181c 0x381c 0x381c 0x381c 0x381c 0x1818 0x1838 0x1c38 0x0ff0 0x07e0 0x0180
.word SHAPES+16 0x0040 0x00e0 0x01e0 0x03e0 0x07e0 0x02c0 0x00c0 0x00c0 0x00c0 0x00c0 0x00c0 0x00c0 0x00c0 0x00c0 0x00c0 0x0080
.word SHAPES+32 0x0380 0x0fe0 0x1ff0 0x1c30 0x1830 0x1830 0x0070 0x0060 0x00e0 0x01c0 0x0380 0x0700 0x0e00 0x1ffc 0x3ff8 0x18e0
.word SHAPES+48 0x0380 0x0fe0 0x1ff0 0x1c30 0x0030 0x0070 0x03e0 0x03e0 0x03f0 0x0038 0x0018 0x0018 0x1c38 0x1ff0 0x0fe0 0x0180
.word SHAPES+64 0x0600 0x0600 0x0600 0x0e00 0x0c60 0x1c60 0x1c60 0x3860 0x3ffc 0x3ffc 0x0ce0 0x00e0 0x00e0 0x00e0 0x00e0 0x0040
.word SHAPES+112 0x0018 0x07f8 0x0ff8 0x0e00 0x0c00 0x0d80 0x0fe0 0x0ff0 0x0038 0x0018 0x0018 0x0038 0x1830 0x1ff0 0x0fe0 0x0380
.word SHAPES+128 0x0020 0x0070 0x01e0 0x03c0 0x0700 0x0700 0x0e00 0x0dc0 0x1ff0 0x1ff0 0x1e38 0x1c18 0x0c38 0x0ff0 0x07e0 0x0180
.word SHAPES+144 0x0018 0x1ff8 0x1ff8 0x0038 0x0030 0x0070 0x0060 0x00e0 0x00c0 0x01c0 0x01c0 0x0180 0x0380 0x0380 0x0300 0x0300
.word SHAPES+160 0x0180 0x07c0 0x0ff0 0x0c70 0x0c30 0x0e70 0x07e0 0x03c0 0x07f0 0x0e70 0x1c38 0x1c38 0x1c38 0x0ff0 0x07e0 0x0180
.word SHAPES+176 0x0180 0x07e0 0x0ff0 0x0c38 0x1c38 0x1c78 0x0ff8 0x0ff0 0x03b0 0x0030 0x0070 0x0060 0x0060 0x00e0 0x00c0 0x0040

        mode tape
        mov y, 0
fresh:  mark uio0
round:  guard off
        do 1 { now: }           # time counts from here
        mov h, next
        fork 12
        st x, [my]
        mov q, QUIET
        bge y, 5, uart
        mov z, x
        bne y, 0, spi

        ld x, [z+PAIRS]
        st x, [my+1]
        mov pins, x             # in is scl, ck is sda
        mode tape limit
        mov z, 40
look:   do 1 { fall: get }
        mov x, io
        bclr x, 0, skip
        do 1 { now: get }
        mov x, io
        bset x, 0, begin        # sda fell while scl stayed high
skip:   dec z, look
        fail
begin:  ld x, [my+1]
        shr pins, x, 5
        do 1 { fall: is0 }
        do 9 { rise: get ; fall: issame }
        mov x, io
        claim x != 0            # a select line stays low, an address does not
        claim x clear 0         # somebody answered
        do 9 { rise: get ; fall: issame }
        mov x, io
        jmp won

spi:    ld x, [z+LINES]
        blt y, 3, first
        ld x, [z+LINES+12]
first:  st x, [my+1]
        mov x, 12               # frames to look at
        st x, [my+2]
        mov z, 3                # good ones needed
frame:  ld x, [my+1]
        guard off
        mode tape limit
        shl pins, x, 5          # ck is select
        do 1 { fall: }
        shr pins, x, 5          # in is data, ck is clock
        and x, 31
        or guard, x, 96         # select stays low for a whole byte
        bset y, 0, bits
        mode tape limit inv_ck
bits:   do 7 { rise: get ; fall: issame }
        mov x, io
        beq x, 0, quiet         # a quiet wire proves nothing
        beq x, 127, quiet
        do 1 { rise: get }
        mov x, io
        dec z, frame
        jmp won
quiet:  ld x, [my+2]
        sub x, 1
        st x, [my+2]
        claim x != 0
        jmp frame

uart:   and z, x, 3
        ld pins, [z+PINS]
        sub z, y, 5             # three rates a round
        blt z, 3, upright
        sub z, 3
upright: shl p, z, 1
        add z, z, p
        shr p, x, 2
        add z, p
        claim z < 8
        jal x, pace
        mode lsb tape limit
        blt y, 8, quietly
        mode lsb tape limit inv_in inv_ck
quietly: do 1 { edge: is1 }      # a quiet wire is high, so inverted levels show here
        jmp start
byte:   mov q, QUIET
        do 1 { fall: }
start:  ld q, [my+2]
        do 1 { p: is0 ; p: is0 }
        do 8 { q: get ; p: issame }
        do 1 { q: is1 }
        mov x, io
        dec z, byte
        bge y, 16, named

        cut                     # slow bytes often fit a faster rate too, so slowest fit wins
        mov x, 16+5             # first round of this polarity, plus 16 for this pass
        blt y, 8, settle
        mov x, 16+8
settle: mov y, x
        mov h, faster
        mov x, 7
slow:   st x, [my+1]
        mov z, x
        jal x, pace
        rewind 8
        do 1 { now: }
        jmp byte
faster: idle                    # drops a byte whose stop bit was wrong
        ld x, [my+1]
        beq x, 0, none
        sub x, 1
        jmp slow
pace:   ld p, [z+RATES]         # samples at 5 and 10 sixteenths of a bit, so 3 bits in one show
        shr q, p, 4
        shr z, p, 2
        add z, q
        sub q, p, z
        st q, [my+2]
        mov p, z
        mov z, 8
        mov q, QUIET
        jr x
named:  and y, 15
        ld z, [my+1]
        ld x, [my]
        and x, 3                # wire
third:  blt z, 3, quick
        add y, 1
        sub z, 3
        jmp third
quick:  shl z, 2
        or x, x, z
        st x, [my]

won:    cut
        ld x, [my]
        push 1, y
        push 1, x
        guard off
        mov h, decode
        rewind 8
decode: do 1 { now: }
        beq y, 0, idle
        blt y, 5, frames
        mode lsb tape
        blt y, 8, greet
        mode lsb tape inv_in inv_ck
greet:  mov y, -8               # place in a drawing, below 0 before it starts
text:   mov h, text
        do 1 { fall: ; p: is0 }
        do 1 { p: is0 }
        do 8 { q: get ; p: }
        do 1 { q: is1 }
        mov q, io
        push 1, q
        jal x, keep
        ld q, [my+2]
        jmp text

frames: mov p, y
words:  guard off
        ld x, [my+1]
        mov h, words
        mode tape
        shl pins, x, 5
        do 1 { fall: }
        shr pins, x, 5
        and x, 31
        or guard, x, 96
        mov y, -4
        bset p, 0, more
        mode tape inv_ck
more:   do 8 { rise: get }
        mov q, io
        push 1, q
        jal x, keep
        jmp more

idle:   mode tape
        mov h, idle
        ld x, [my+1]
        mov pins, x
        do 1 { fall: is1 }
again:  ld x, [my+1]
        shr pins, x, 5
        mov h, moved
        mov y, -2
        mov p, 0x200            # marks first byte after a start
item:   do 9 { rise: get ; fall: issame }
        or q, p, io
        push 1, q
        mov p, 0
        shr q, 1
        and q, 0xff
        jal x, keep
        jmp item
moved:  do 1 { now: get }       # sda moved while scl was high
        mov z, io
        bset z, 0, idle         # stop
        jmp again               # start again

# puts byte q at place y, and goes on to a last race once a drawing is whole
keep:   bge y, 32, past
        st x, [my+3]
        shr z, y, 1
        ld x, [z+DOTS]
        shl x, 8
        or x, x, q
        st x, [z+DOTS]
        ld x, [my+3]
past:   add y, 1
        beq y, 32, digit
        jr x

digit:  guard off
        mode
        wire                    # an unset wire reads high
        mov h, sure
        do 1 { now: }
        fork 10
        st x, [my]
        shl y, x, 4
        blt x, 5, near
        add y, 32               # queue 1 lies in between
near:   mov x, 0                # dots that differ from this digit
        mov z, 0
row:    ld p, [z+DOTS]
        add z, z, y
        ld q, [z+SHAPES]
        sub z, z, y
        xor p, p, q
        shr q, p, 1
        and q, 0x5555
        sub p, p, q
        shr q, p, 2
        and q, 0x3333
        and p, 0x3333
        add p, p, q
        shr q, p, 4
        add p, p, q
        and p, 0x0f0f
        shr q, p, 8
        add p, p, q
        and p, 31
        add x, x, p
        add z, 1
        blt z, 16, row
        shl x, 4
        mov p, 8192             # worst digit fails first, best one last
        sub p, p, x
        ld x, [my]
        add p, p, x
        do 1 { p: is0 }
sure:   ld x, [my]
        or x, 0x8000
        push 1, x
        halt

next:   add y, 1
        beq y, 11, none
        mov h, fresh
        rewind 8
        jmp round
none:   mov y, 0                # no guess fits, record afresh
        jmp fresh
