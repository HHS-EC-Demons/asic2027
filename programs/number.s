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
.equ PINS 44
.word PINS T0|T0<<5 T1|T1<<5 T2|T2<<5 T3|T3<<5
.equ BELOW 0            # ink below each row, tables above are free once a drawing comes
.equ DOTS 16            # 16 rows
.equ ABOVE 32
.equ COUNTS 0
.equ CHOSEN 504         # kinds with weights, for each row of zones
.word CHOSEN 0x30f8 0x2fef 0x2f7f 0x0174
.equ EXTRA 468
.word EXTRA 26 85 36 38 31 36 34 29 0 36
.equ PLACES 452         # 12 words before weights 12 to 35 of each digit, weights 0 to 11 are in page digit
.word PLACES 36 60 84 108 148 172 196 220 468 408
# weights plus 8, four in a word for zones from left to right
.word 260 0x6cdb 0x58aa 0xc359 0x518b 0x7886 0x75b8 0xff98 0x7a98 0x9661 0x998a 0x86ac 0x6167
.word 48 0x79ff 0xbf14 0xf898 0x1f87 0x78c5 0xb9cc 0xa766 0x7b99 0x8361 0xca56 0xa966 0xca87
.word 60 0x1575 0x59bb 0x9f19 0xff58 0x69c4 0x9bc9 0x937b 0xd856 0x17bf 0x335b 0x8854 0xca86
.word 276 0xf611 0x88cb 0x2111 0x1581 0x42ff 0xa764 0x1117 0x966b 0x8451 0x4bbd 0x4528 0xf713
.word 72 0xda76 0xafb1 0x153a 0x1d48 0xf111 0xd85f 0x1b2f 0xd276 0x817f 0x1aa9 0x16b1 0x4962
.word 84 0xfa3c 0xfdfd 0x18b2 0x1198 0x811b 0x166f 0x4a9a 0x6dfb 0x3211 0xbace 0xfffd 0x9b8c
.word 292 0x8eff 0x8877 0x89de 0xb9ff 0xbb61 0x658f 0x4cd5 0x8644 0x964c 0x479b 0x4355 0x4c9a
.word 96 0xb9ca 0xf75a 0x1166 0x1722 0x168c 0x8651 0xa635 0x8878 0x977d 0xca74 0x77a9 0xeed9
.word 108 0x4b78 0x6679 0xfb45 0x1cb9 0x12af 0xa567 0xcbb8 0x7b39 0xb743 0x2bdf 0xaa9f 0xfb4b
.word 308 0x3aaf 0xb87a 0xffe8 0xb7fd 0x9b11 0x8949 0x1a9c 0x839b 0x5771 0x5a41 0x15cb 0xdfd3
.word 120 0x5711 0xdffe 0x9188 0x1146 0x17c5 0x1749 0x8aef 0x57bf 0x6661 0xb676 0xc89f 0x616d
.word 132 0xdfe3 0x1652 0x917b 0x2967 0xfc41 0x869a 0x1115 0x6335 0x7fff 0xcfd1 0xa846 0xf871
.word 324 0x5431 0x137b 0x8116 0xeffb 0xcaff 0x22ac 0x1bf6 0x9d86 0x8b91 0x9788 0xc7a1 0x534a
.word 160 0xadaf 0xdcba 0x1115 0xfe88 0x9df4 0x8785 0x4df8 0xaa95 0xceb3 0x559b 0x6777 0xa896
.word 172 0x8369 0x58bf 0x15c7 0x1689 0x88f6 0x89b9 0x26f5 0x5567 0x9411 0xa11f 0x457a 0x258a
.word 340 0xa761 0xcb86 0x16fd 0x4211 0x42bf 0x575d 0x9fa9 0x8b88 0x898f 0x9843 0x98dc 0x16fe
.word 184 0xbbaf 0x2211 0xf4fd 0xfeea 0x18b1 0x599a 0x4411 0x9879 0x5844 0x6588 0x867f 0x169a
.word 196 0xfd86 0x88aa 0x8698 0x4566 0x9c8b 0xe587 0x1111 0x677a 0x3bff 0xbd89 0x8769 0xd866
.word 356 0x119c 0x8987 0x714b 0x9131 0x48fb 0xd644 0x6fe9 0xa955 0x658f 0xaa79 0x54ee 0x11dd
.word 208 0x434c 0xcd89 0x91dc 0x9c99 0xbc9a 0xf639 0xbab1 0x9889 0x79a5 0xeea7 0xacbb 0x8989
.word 220 0x14b7 0x8adf 0xf649 0x1f97 0x1498 0x18a8 0xfea9 0x7777 0x14ff 0x18fc 0xbd37 0x9c86
.word 372 0x99a7 0x475a 0xfff5 0xfb77 0x5117 0x9f86 0x3abb 0xb946 0x7991 0x13aa 0x1171 0xf276
.word 232 0xd5af 0x5b99 0xf148 0x1189 0x785a 0x145c 0x2c64 0x997b 0x3d91 0x78a8 0x4571 0x19a9
.word 244 0xa475 0xc98f 0x11aa 0x159c 0x1511 0x158f 0x7ac7 0x78cc 0xf931 0x1141 0x8caf 0x18a8
.word 388 0xbccc 0x79a5 0x78ff 0x119c 0xbc11 0x946a 0x9fe9 0x76ea 0x96bf 0x9834 0xffaf 0xb875
.word 480 0x8c61 0x116f 0x2f7a 0x6a59 0xf8ff 0xb9ca 0x949d 0x68e9 0x757a 0xef79 0x6bcf 0xfc77
.word 492 0x697d 0x2711 0x1e9a 0xfc65 0x16c1 0xa9b8 0xffa6 0xa956 0x48ff 0x3a47 0x7831 0xe615
.word 404 0xffff 0xfdd9 0x16e9 0x35df 0xef11 0x9ad3 0xffb4 0x4a99 0xac71 0xc79f 0xf977 0x1cb4
.word 420 0x5b96 0x517f 0x118a 0xff58 0x1114 0xfd9c 0xf35a 0x9954 0xba33 0x548c 0xf45d 0x1777
.word 436 0x1d89 0x4267 0x6176 0xf714 0xfffc 0xf711 0x11ef 0x1398 0x9747 0xf88d 0x3418 0x4578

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
lower:  st x, [z+BELOW-1]
        ld y, [z+DOTS-1]
        or x, x, y
        dec z, lower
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
        fork 10
        mov z, x
        ld y, [z+EXTRA]
        ld p, [z+PLACES]
        st p, [my]
        mov z, 0
four:   ld q, [z+COUNTS]
        beq q, 0, done4
        st z, [my+1]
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
least:  ld x, [z+258]           # sum of each digit
        sub q, x, p
        bclr q, 15, above
        mov p, x
above:  add z, 16
        blt z, 160, least
        mov y, 32               # copy x stands for digit x
        mov h, sure
        do 1 { now: }
        fork 10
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
