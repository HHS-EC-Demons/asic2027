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
.equ BELOW 0            # ink below each row, tables above are free once a drawing comes
.equ DOTS 16            # 16 rows
.equ ABOVE 32
.equ COUNTS 0
.equ CHOSEN 504         # kinds with weights, for each row of zones
.word CHOSEN 0x1af8 0x2fff 0x2e7e 0x0961
.equ EXTRA 468
.word EXTRA 21 117 45 44 38 37 26 30 0 34 40
.equ PLACES 452         # 12 words before weights 12 to 35 of each digit, weights 0 to 11 are in page digit
.word PLACES 36 60 84 108 148 172 196 220 468 408
# weights plus 8, four in a word for zones from left to right
.word 260 0x5bc9 0x6798 0xf367 0x226b 0x6a71 0xf4b6 0x6c9f 0x85ba 0x6ba7 0xa591 0xbb9b 0x64ba
.word 48 0x8869 0x6157 0x38ff 0xbf51 0xff19 0xff78 0xaaa7 0xdacb 0xb888 0x6871 0xac77 0x8873
.word 60 0xab77 0x1688 0x7aff 0x1f67 0x16f1 0xdac7 0x826a 0x8b76 0x526b 0x5715 0xe777 0xfaaf
.word 276 0xd321 0x17ca 0x4111 0x1642 0xf7fd 0x15d5 0xf641 0xbf11 0x959d 0x8711 0x69af 0x2516
.word 72 0x1979 0xf212 0xfff8 0xff61 0x1167 0x1a5d 0xf111 0x847f 0x8c3f 0x516f 0x677a 0x34a1
.word 84 0x6842 0xf31f 0xffca 0x1156 0x8115 0x161f 0x3186 0x5baa 0xc18e 0xfff8 0xca99 0xf511
.word 292 0x4dcf 0x9844 0x9adf 0xacff 0xbc11 0xf27b 0xf5af 0xa3e8 0xa861 0xc44f 0x379f 0x6471
.word 96 0xa878 0x1c7e 0x64a6 0xfa66 0x1163 0x1531 0x178c 0x9651 0xb356 0xaa7f 0xa964 0x77a8
.word 108 0xfef9 0x197e 0x78ab 0x1bcc 0x146f 0x9761 0xfc88 0x9b4b 0x34fc 0x78ab 0xfd1b 0xab3a
.word 308 0x177f 0x768a 0xffbb 0x89a8 0xaa11 0x9319 0x195c 0x686c 0xa3a8 0x3881 0x1941 0x15c9
.word 120 0x67df 0xcfb7 0x1111 0xfff9 0x1586 0x1175 0xf8b5 0x8681 0x7aaf 0x4971 0x538e 0xcdcf
.word 132 0x515b 0x8cf9 0x1154 0xfb48 0xfb81 0xf69d 0x111c 0x8fc1 0x8f91 0x744e 0xd7a5 0x8a8f
.word 324 0x3231 0x867a 0xa112 0xdff6 0xbfff 0x17e1 0x1c11 0x11af 0x8b89 0xbca1 0x8895 0xd881
.word 160 0xc995 0x4632 0x8fcf 0xecfc 0x1111 0x3ea7 0xbff6 0x9891 0x1dfb 0xbeb1 0x87a7 0x6761
.word 172 0xcaa4 0x9855 0x178a 0x1a4d 0xbcc3 0xeca6 0x24f8 0x835b 0xd368 0x239a 0x31cc 0xfa51
.word 340 0x6998 0xab48 0x71fc 0x5a21 0x31ef 0x1cd6 0x1891 0x6b4d 0xac9a 0x898f 0x8734 0xa7ec
.word 184 0x6751 0x24ff 0x9acf 0x7121 0x76fc 0xf8fd 0xb6c5 0x1788 0x3611 0x7a47 0x3479 0x779b
.word 196 0x687a 0xfe47 0xc996 0x8843 0xbc6f 0xc563 0x1136 0x7d85 0xad5d 0x8779 0xe577 0x6a73
.word 356 0x119f 0xaa77 0x817b 0x8144 0x1af1 0x69e8 0xf9b6 0xfd21 0x9846 0xa79f 0xdb78 0x23cf
.word 208 0x9979 0x11fc 0x2244 0xcfa7 0x166b 0x1889 0x1baf 0xf519 0xff65 0x8ca5 0xdf9a 0x9bc9
.word 220 0x7989 0x11aa 0x7aff 0x1f97 0x158a 0x19a7 0xff9b 0x6bb6 0x71bd 0x6d17 0xaaa7 0xccfb
.word 372 0x6877 0x153a 0xeff7 0xfc54 0x4115 0x131b 0x164f 0xbf58 0xe869 0x4a95 0x16ba 0x1171
.word 232 0x6797 0xc157 0x81a9 0xbcb9 0x6156 0x11a8 0x584d 0x147a 0x1795 0x3e84 0x79ae 0x1561
.word 244 0x19a7 0xb488 0xf967 0x1b6a 0x1151 0x185a 0x99b8 0x4778 0xa183 0x6fdf 0x15dc 0x83d1
.word 388 0x8d9c 0x57b6 0x8bff 0x139a 0x9b17 0x1f9b 0x88f9 0x91c9 0xb8c6 0x76cf 0x6731 0xffbd
.word 480 0xa9bf 0x9a8a 0x6b71 0x117d 0xff68 0xc855 0xb9fc 0xb9d4 0x1187 0x6993 0xcc79 0x4ccf
.word 492 0xfda5 0x1989 0x6911 0xfc49 0x11b1 0xbaa7 0xff78 0x8ba7 0x1741 0x3711 0xc657 0x9bef
.word 404 0xffef 0xfbc8 0x1af4 0x16bf 0x9f11 0x11ff 0x9bff 0xa7f6 0x7ca6 0x7c91 0xe8bb 0xf781
.word 420 0xc27e 0x3f75 0x6b87 0x31af 0xf178 0xff56 0x1111 0xfb99 0x716a 0xad4d 0x1678 0xf11b
.word 436 0x1678 0x4f63 0x4264 0xf845 0xffff 0xf745 0x11bf 0x975a 0xe943 0x115c 0x7477 0x199d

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
        beq y, 11, none
        mov h, fresh
        rewind 8
        jmp round
none:   mov y, 0                # no guess fits, record afresh
        jmp fresh
