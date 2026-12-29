# finds which protocol runs on uio0 to uio3 as identify.s does, then names a digit drawn in 32 bytes
#   round 0 i2c    1 to 4 spi, odd rounds sample on a rise    5 to 7 uart    8 to 10 inverted uart
#   round 32 is a last race, where copy 0 to 9 stands for a digit and copy 10 for a drawing which is none
# queue 1 gets round and guess, then everything sent since recording began, then 0x8000 and a digit or 10
# a drawing has 16 rows of 16 dots, and comes behind 8 bytes of uart, 2 of i2c or 4 of a spi frame
# weights were fitted on four public sets of handwritten digits, digits/data.py has their names and licences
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
.equ PINS 44
.word PINS T0|T0<<5 T1|T1<<5 T2|T2<<5 T3|T3<<5
.equ REST 6000          # so much silence at most goes on tape before a first edge
.equ BELOW 0            # ink below each row, tables above are free once a drawing comes
.equ DOTS 16            # 16 rows
.equ ABOVE 32
.equ COUNTS 0
.equ CHOSEN 504         # kinds with weights, for each row of zones
.word CHOSEN 0x32b9 0x3fed 0x2f79 0x09a3
.equ EXTRA 468
.word EXTRA 71 223 158 80 171 57 56 118 0 125 156
.equ PLACES 452         # 12 words before weights 12 to 35 of each digit, weights 0 to 11 are in page digit
.word PLACES 36 60 84 108 148 172 196 220 468 408
# weights plus 8, four in a word for zones from left to right
.word 260 0x5679 0x46bf 0xa987 0x1561 0xdd66 0xf187 0x75f7 0x8fdf 0x99b9 0x7a76 0x3168 0x1254
.word 48 0x3177 0x9b64 0xa117 0xf649 0xa9a5 0x98d8 0x114b 0x8ff8 0x8a87 0x9734 0x897d 0x1411
.word 60 0x7747 0x1f18 0x1f1a 0x1ab8 0x9ccb 0xfcf7 0xafd4 0x2911 0x7411 0x11df 0xcad6 0xffd1
.word 276 0x16aa 0xb411 0x17cf 0x3711 0xa9ad 0x113f 0xac39 0x11fc 0x5679 0x699b 0x1511 0x9511
.word 72 0x7786 0xff8f 0x1128 0x1143 0xf111 0x577f 0x1111 0xffcf 0x8281 0x169b 0x1952 0xfa1f
.word 84 0x16d7 0x12c2 0x1186 0xf11f 0x1921 0x5dcb 0x48b5 0xb98a 0x9578 0xfc23 0x678a 0xf711
.word 292 0x89cf 0x69af 0xd747 0x1f61 0xff11 0xf11b 0x92cc 0xffff 0x9751 0x149c 0x1513 0x9f17
.word 96 0x1164 0x98df 0x1111 0x1131 0x1929 0x3862 0x3111 0xf6df 0xa876 0x7689 0xcac9 0x4d7f
.word 108 0x6142 0x5377 0x13c7 0x14bd 0x9781 0xfdfb 0x8a79 0x9755 0x4abf 0x7111 0x9c5a 0xad65
.word 308 0x6cfc 0x135f 0x845a 0x7f81 0xfd11 0xf117 0xb77a 0xacff 0x75da 0x1731 0x1689 0x5fc1
.word 120 0x1111 0xffff 0x5187 0x1175 0xf911 0x1a71 0x11c1 0xfaff 0x749a 0xb9bf 0x511c 0xcfd6
.word 132 0x1111 0x111c 0xa118 0xfa11 0xa78f 0x1475 0x7df7 0xb711 0x9f91 0xdfff 0xc6d1 0x6f8b
.word 324 0x5687 0x1111 0xf79f 0x1612 0xffc7 0xf895 0x646e 0xafff 0x8db5 0xa795 0x8551 0x1945
.word 160 0x1413 0xffda 0x1112 0x1aa5 0x9ff1 0xfcb1 0x1111 0xcdf9 0x99d9 0x5442 0xa577 0xdf83
.word 172 0x1111 0x11c6 0x1157 0x1878 0xc991 0x43c8 0x2388 0xf89c 0x1721 0xffb2 0x239b 0x1111
.word 340 0x5d95 0x855a 0xf97c 0x11f9 0x5c69 0x1999 0x67af 0x1547 0x8ca9 0x5511 0xb7bd 0x16ed
.word 184 0xdb9f 0x5811 0x14de 0x1afb 0xf433 0x4891 0x11c7 0x5811 0xa641 0x97bf 0x145f 0xff71
.word 196 0x118f 0x136a 0x1114 0xfb11 0xb765 0x1511 0x6cf9 0xb711 0xbf71 0xdfff 0xbaa3 0x8f9f
.word 356 0x947a 0x117f 0xcea7 0x1163 0xad81 0xfb8a 0x92b8 0xffc8 0x7857 0xbd66 0x11bf 0x11ba
.word 208 0x1116 0xdff1 0x11bc 0x48a9 0x497a 0x8819 0x1111 0xffe8 0x8a8a 0x99cd 0x5779 0x35f1
.word 220 0x6858 0x1468 0x1b86 0x1871 0x1bbb 0xffbc 0x8bf6 0x8a81 0x53c1 0x1141 0x98f6 0x1cf6
.word 372 0xbfbb 0x6544 0x313f 0x3fb1 0xc511 0x111a 0xbf4b 0x5acf 0xa874 0x31db 0x1111 0x7746
.word 232 0x7111 0xfeec 0x1132 0x1161 0x4a49 0x1877 0xa147 0xadff 0x59a8 0x1551 0x179a 0xd998
.word 244 0x9516 0x1179 0x116a 0x1111 0x1841 0xf9a4 0x79cb 0x1111 0x91a1 0xbf99 0x13ea 0x1217
.word 388 0x58ba 0x7579 0xb868 0x1ea9 0xab11 0xf81a 0xa1f7 0x9dfb 0x86d7 0x1551 0xec5c 0x7d89
.word 480 0x6a51 0x11dc 0x1b96 0x13a5 0x47ac 0x5ac1 0x1111 0x17fd 0x67a9 0x98af 0xf968 0x1b97
.word 492 0x5713 0x13ac 0xf189 0x1151 0x19da 0xffc5 0x9cf7 0x9711 0x1cb4 0x1171 0xb8c4 0xfff4
.word 404 0x27eb 0xc777 0xfa89 0x1fd1 0x6f11 0x113d 0xc6e7 0xfff9 0x5cb9 0xa296 0xd641 0x1fa5
.word 420 0x1711 0x41af 0x118a 0x9f56 0x1111 0xff94 0x1111 0xf2af 0xa764 0xb13b 0x146a 0xaf81
.word 436 0x116a 0x1147 0x1112 0xfc11 0xc811 0x11ff 0x76aa 0xb611 0xfc61 0x9adc 0x6696 0x1cca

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

# puts byte q at place y, and goes on to a name once a drawing is whole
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
        jal p, home
        mov x, 0
        mov z, 16
lower:  sub z, 1
        st x, [z+BELOW]
        ld y, [z+DOTS]
        or x, x, y
        bne z, 0, lower
        mov x, 0
upper:  st x, [z+ABOVE]
        ld y, [z+DOTS]
        or x, x, y
        add z, 1
        blt z, 16, upper

        mov y, 34               # each copy counts dots of one kind in 16 zones
        mov h, counted
        fork 14
        mov z, 0
zones:  mov y, 0                # four counts for zones beside each other
row:    mov p, id
        jr p, kinds
kinds:  jmp ink
        jmp across
        jmp down
        jmp falling
        jmp rising
        jmp top
        jmp side
        jmp corner
        jmp ledge
        jmp bay
        jmp cup
        jmp hole
        jmp sky
nook:   ld p, [z+DOTS]          # no ink, but some right above and on its left
        shr q, p, 1
        or q, q, p
        xor q, q, p
        ld p, [z+DOTS-1]
        and q, q, p
        jmp tally
across: ld p, [z+DOTS]          # four beside each other
        shl q, p, 1
        and p, p, q
        shl q, p, 2
        and q, q, p
        jmp tally
down:   ld q, [z+DOTS+2]        # three below each other
        ld p, [z+DOTS+1]
        and q, q, p
        jmp base
falling: ld q, [z+DOTS+2]       # three on a slope
        shl q, 1
        ld p, [z+DOTS+1]
        and q, q, p
        shl q, 1
        jmp base
rising: ld q, [z+DOTS+2]
        shr q, 1
        ld p, [z+DOTS+1]
        and q, q, p
        shr q, 1
base:   ld p, [z+DOTS]
        and q, q, p
        jmp tally
side:   ld q, [z+DOTS]          # none on its left
        shr p, q, 1
        or q, q, p
        xor q, q, p
        jmp tally
corner: ld q, [z+DOTS]          # none on its left and right above
        shr p, q, 1
        or q, q, p
        xor q, q, p
        jmp roof
top:    ld q, [z+DOTS]          # none right above
roof:   ld p, [z+DOTS-1]
        or q, q, p
        xor q, q, p
        jmp tally
ledge:
bay:    ld p, [z+DOTS]          # no ink here and further right
        sub q, p, 1
        or q, q, p
        xor q, q, p
        mov p, id
        beq p, 9, shut
        ld p, [z+ABOVE]         # some above, none below
        and q, q, p
        ld p, [z+BELOW]
        or q, q, p
        xor q, q, p
        jmp most
cup:
hole:   ld p, [z+DOTS]          # no ink, but some on both sides
        rev x, p, 16
        sub q, zero, x
        or x, x, q
        rev x, 16
        sub q, p, 1
        or q, q, p
        or x, x, q
        xor q, x, q
        mov p, id
        beq p, 10, open
shut:   ld p, [z+ABOVE]         # some above and below
        and q, q, p
        jmp floor
sky:    ld p, [z+DOTS]          # a row without ink
        mov q, 0
        bne p, 0, tally
        mov q, 0xffff
open:   ld p, [z+ABOVE]         # none above, some below
        or q, q, p
        xor q, q, p
floor:  ld p, [z+BELOW]
        and q, q, p
        jmp most
ink:    ld q, [z+DOTS]
most:   and q, 0xeeee           # three dots of four, since a count of 16 would not fit
tally:  shr p, q, 1             # adds dots of q to four counts of 4 bits
        and p, 0x5555
        sub q, q, p
        shr p, q, 2
        and p, 0x3333
        and q, 0x3333
        add q, q, p
        add y, y, q
        add z, 1
        bset z, 0, row
        bset z, 1, row
        mov p, z
        shr z, 2
        st y, [my+z+15]         # row of zones 0 to 3
        mov z, p
        blt z, 16, zones
        fail                    # last copy goes on

counted: jal p, home
        mov p, 0                # counts with weights move beside each other
        mov y, 0
level:  mov z, y
        ld q, [z+CHOSEN]
        add z, 256
take:   bclr q, 0, leave
        ld x, [z]
        mov y, z
        mov z, p
        st x, [z+COUNTS]
        add p, 1
        mov z, y
leave:  shr q, 1
        add z, 16
        blt z, 480, take
        and y, z, 3
        add y, 1
        blt y, 4, level

        mov y, 33               # each copy adds up weights of one digit
        mov h, summed
        fork 11
        mov z, x
        ld y, [z+EXTRA]
        ld p, [z+PLACES]
        st p, [my]
        mov z, 0
four:   ld q, [z+COUNTS]
        beq q, 0, done4
        st z, [my+1]
        mov x, 0x8888           # copy 10 has no weights, only 8 which all others add too
        mov p, id
        beq p, 10, times
        blt z, 12, near
        ld p, [my]
        add z, z, p
        blt z, 432, far
        bge z, 480, far
        add z, 4                # words 0 to 3 of a page are in use
far:    ld x, [z]
        jmp times
near:   ld x, [my+z+4]
times:  and p, x, 15            # a weight times a count
        bclr q, 0, twos
        add y, y, p
twos:   shl p, 1
        bclr q, 1, fours
        add y, y, p
fours:  shl p, 1
        bclr q, 2, eights
        add y, y, p
eights: shl p, 1
        bclr q, 3, zone
        add y, y, p
zone:   shr x, 4
        shr q, 4
        bne q, 0, times
        ld z, [my+1]
done4:  add z, 1
        blt z, 36, four
        st y, [my+2]
        fail

summed: jal p, home
        mov p, 0x7fff
        mov z, 0
least:  ld x, [z+258]           # sum of each copy
        sub q, x, p
        bclr q, 15, above
        mov p, x
above:  add z, 16
        blt z, 176, least
        mov y, 32               # copy x stands for digit x, or 10 for none
        mov h, sure
        do 1 { now: }
        fork 11
        ld x, [my+2]
        sub p, x, p
        shl p, 1
        add p, 128
        do 1 { p: is0 }         # least sum fails first, best one last
sure:   mov x, id
        or x, 0x8000
        push 1, x
        halt

home:   mov x, id               # goes on in slot 0, so copy x of a fork gets slot x
        beq x, 0, there
        spawn home
        halt
there:  jr p

next:   add y, 1
        beq y, 11, fresh        # no guess fits, so record afresh
        mov h, fresh
        rewind 8
        jmp round
