# finds which protocol runs on uio0 to uio3, on which wires and at which rate
# 124 guesses in 11 rounds, and every round hears one recording from its start
#   round 0 i2c    1 to 4 spi, odd rounds sample on a rise    5 to 7 uart    8 to 10 inverted uart
# queue 1 gets round and guess, then everything sent since recording began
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
.equ RATES 36           # clocks per bit
.word RATES 65 130 260 521 1042 1563 3125 6250
.equ PINS 44
.word PINS T0|T0<<5 T1|T1<<5 T2|T2<<5 T3|T3<<5
.equ REST 6000          # so much silence at most goes on tape before a first edge

fresh:  mode tape limit
        mark uio0
        mov h, fresh            # all wires were silent, so mark a new moment
        mov q, REST
        mov y, -1               # no round yet
        do 1 { now: }
        fork 4
        mov z, x
        ld pins, [z+PINS]
        do 1 { edge: }          # a first wire moves
        cut
        jmp next
round:  guard off
        do 1 { now: }           # time counts from here
        mov h, next
        fork 12
        st x, [my]
        mov q, -1               # 1.1 ms of silence ends a guess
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
byte:   mov q, -1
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
        beq x, 0, fresh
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
        mov q, -1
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
        blt y, 5, words
        mode lsb tape
        blt y, 8, text
        mode lsb tape inv_in inv_ck
text:   mov h, text
        do 1 { fall: ; p: is0 }
        do 1 { p: is0 }
        do 8 { q: get ; p: }
        do 1 { q: is1 }
        push 1, io
        jmp text

words:  guard off
        ld x, [my+1]
        mov h, words
        mode tape
        shl pins, x, 5
        do 1 { fall: }
        shr pins, x, 5
        and x, 31
        or guard, x, 96
        bset y, 0, more
        mode tape inv_ck
more:   do 8 { rise: get }
        push 1, io
        jmp more

idle:   mode tape
        mov h, idle
        ld x, [my+1]
        mov pins, x
        do 1 { fall: is1 }
again:  ld x, [my+1]
        shr pins, x, 5
        mov h, moved
        mov z, 0x200            # marks first byte after a start
item:   do 9 { rise: get ; fall: issame }
        or z, z, io
        push 1, z
        mov z, 0
        jmp item
moved:  do 1 { now: get }       # sda moved while scl was high
        mov z, io
        bset z, 0, idle         # stop
        jmp again               # start again

next:   add y, 1
        beq y, 11, fresh        # no guess fits, so record afresh
        mov h, fresh
        rewind 8
        jmp round
