# names any of nine protocols on uio0 to uio3 in any wire order, then tells what was sent
# 268 guesses, 4 for ethernet at each first edge, then rounds of 12 which hear one recording
# queue 1 gets a name, then a word with wires, then all traffic since recording began
#   1 uart    2 spi    3 i2c    4 usb    5 ethernet    6 jtag    7 swd    8 ps/2    9 can
# wires are 20 to 23, bits 14 to 10 clock, 9 to 5 data, 4 to 0 select, tdo or place in RATES,
# bit 15 for an inverted uart or an spi which samples on a fall
# in traffic bit 15 marks a first word of each message, and with can bit 14 an id of 29 bits,
# of which 11 are told
# polynomial slot 1 must hold 0x4cd1, which is crc 15 for low bit first
.equ T0 20
.equ T1 21
.equ T2 22
.equ T3 23
.equ W0 T0<<5|T0<<10
.equ W1 T1<<5|T1<<10
.equ W2 T2<<5|T2<<10
.equ W3 T3<<5|T3<<10
.equ WATCH 3680          # a copy which ends its round, while each guess has bit 14 set by a clock wire
.equ TURN 1<<15         # a uart turned around
.equ RATES 0            # clocks per bit, nine for uart, five more for can, then two for a watch
.word RATES 60 65 130 260 521 1042 1563 3125 6250 120 240 480 600 720 5000 15625
.word RATES+16 1920 12500 25000 50000   # four rare rates of a uart, and a watch also uses two
.word RATES+T0 4 4 4 4  # scl is high 67 ns after a start of i2c, but low there in an spi of 5 mhz
# a round takes 13 words of a table, and one of these is a watch, which counts TICKS in its rate
.equ ASKS 24
.word ASKS WATCH|24     # which also gives a rate of 3704 clocks
.equ PAIRS 25           # clock data clock
.word PAIRS+0 T0|T1<<5|T0<<10 T0|T2<<5|T0<<10 T0|T3<<5|T0<<10
.word PAIRS+3 T1|T0<<5|T1<<10 T1|T2<<5|T1<<10 T1|T3<<5|T1<<10
.word PAIRS+6 T2|T0<<5|T2<<10 T2|T1<<5|T2<<10 T2|T3<<5|T2<<10
.word PAIRS+9 T3|T0<<5|T3<<10 T3|T1<<5|T3<<10 T3|T2<<5|T3<<10
.word PAIRS+12 WATCH|8
.equ LINES 39           # select data clock or tdo tms tck, then again with its other data wire
.word LINES-1 WATCH|24  # 0.49 ms at first, since an id at 500 khz takes 0.36 ms
.word LINES+0 T0|T1<<5|T2<<10 T0|T2<<5|T3<<10 T0|T3<<5|T1<<10 T1|T3<<5|T2<<10 T1|T0<<5|T3<<10
.word LINES+5 T1|T3<<5|T0<<10 T2|T0<<5|T1<<10 T2|T1<<5|T3<<10 T2|T1<<5|T0<<10 T3|T2<<5|T1<<10
.word LINES+10 T3|T0<<5|T2<<10 T3|T2<<5|T0<<10 WATCH|7 T0|T3<<5|T2<<10 T0|T1<<5|T3<<10
.word LINES+15 T0|T2<<5|T1<<10 T1|T0<<5|T2<<10 T1|T2<<5|T3<<10 T1|T2<<5|T0<<10 T2|T3<<5|T1<<10
.word LINES+20 T2|T0<<5|T3<<10 T2|T3<<5|T0<<10 T3|T0<<5|T1<<10 T3|T1<<5|T2<<10 T3|T1<<5|T0<<10
.equ CANS 64            # rate and wire
.word CANS+0 9|W0 9|W1 9|W2 9|W3 10|W0 10|W1 10|W2 10|W3
.word CANS+8 0|W0 0|W1 0|W2 0|W3 WATCH|7 11|W0 11|W1 11|W2
.word CANS+16 11|W3 12|W0 12|W1 12|W2 12|W3 13|W0 13|W1 13|W2
.word CANS+24 13|W3
.equ UARTS 89
.word UARTS+0 0|W0 0|W1 0|W2 0|W3 1|W0 1|W1 1|W2 1|W3
.word UARTS+8 2|W0 2|W1 2|W2 2|W3 WATCH|7 3|W0 3|W1 3|W2
.word UARTS+16 3|W3 4|W0 4|W1 4|W2 4|W3 5|W0 5|W1 5|W2
.word UARTS+24 5|W3 WATCH|8
.equ TICKS 115          # how long a round lasts, twice as long in each pass
.word TICKS 8
.equ ROUND 116          # round now heard, 0 once a name is out
.word ROUND LAST-2
.equ QUIET 117          # 0 if all wires were silent before our mark, else REST
.word QUIET REST
.equ KEYS 118           # as in PAIRS, but its watch is shorter
.word KEYS+0 T0|T1<<5|T0<<10 T0|T2<<5|T0<<10 T0|T3<<5|T0<<10 T1|T0<<5|T1<<10 T1|T2<<5|T1<<10 T1|T3<<5|T1<<10
.word KEYS+6 T2|T0<<5|T2<<10 T2|T1<<5|T2<<10 T2|T3<<5|T2<<10 T3|T0<<5|T3<<10 T3|T1<<5|T3<<10 T3|T2<<5|T3<<10 WATCH|14
.equ TAPS 131           # tdo tms tck, those which LINES has behind its watch
.word TAPS+0 T0|T3<<5|T2<<10 T0|T1<<5|T3<<10 T0|T2<<5|T1<<10 T1|T0<<5|T2<<10 T1|T2<<5|T3<<10
.word TAPS+5 T1|T2<<5|T0<<10 T2|T3<<5|T1<<10 T2|T0<<5|T3<<10 T2|T3<<5|T0<<10 T3|T0<<5|T1<<10
.word TAPS+10 T3|T1<<5|T2<<10 T3|T1<<5|T0<<10 WATCH|7
.equ RARE 160           # 500000, 250000 and 31250 baud
.word RARE+0 9|W0 9|W1 9|W2 9|W3 10|W0 10|W1 10|W2 10|W3
.word RARE+8 16|W0 16|W1 16|W2 16|W3 WATCH|6
.equ NAME 184           # name of a round now heard, in bits 15 to 12
.equ STARTS 185         # where a round starts, by its name
.word STARTS debug uart spi i2c usb
.word STARTS+7 lost ps2 idle
.equ UART 1<<12
.equ SPI 2<<12
.equ I2C 3<<12
.equ USB 4<<12
.equ SWD 7<<12
.equ PS2 8<<12
.equ CAN 9<<12
.equ FROM16 2<<9        # this round only plays in passes of 16 ticks or more
.equ FROM64 3<<9
.equ FROM32 2<<9        # and one whose table is at 256 or above, which adds 1 to this shift
.equ FROM512 4<<9
.equ WHERE 194          # where wires of a round are, and a name in bits 15 to 12, last round first
.word WHERE+1 UARTS+13|UART UARTS+13|UART PAIRS|I2C|FROM16 PAIRS|SWD
.word WHERE+5 BOTH|UART|FROM64 SLOW|UART|FROM32 KEYS|PS2|FROM16 KEYS|I2C|FROM64 RARE|UART|FROM16
.word WHERE+10 RARE|UART|FROM16 UARTS|UART UARTS|UART CANS+12|CAN|FROM16 CANS|CAN ASKS|USB LINES+12|SPI
.word WHERE+17 LINES+12|SPI LINES|SPI LINES|SPI ASKS|I2C LINES-1 TAPS SLOWER|UART|FROM512 SLOWER|UART|FROM512
.equ TAPE 0x2000
.equ LSB 0x2008
.equ FALL 0xa002
.equ FLIP 0xa008        # a uart turned around
.equ FAST 0x4000         # played at 8 and not 32 clocks per clock
.equ MODES 218          # line coding of a round, bit 15 for one turned around
.word MODES+1 LIMIT|FLIP LIMIT|LSB TAPE TAPE LIMIT|LSB LIMIT|LSB LSB TAPE LIMIT|FAST|FLIP
.word MODES+10 LIMIT|FAST|LSB LIMIT|FAST|FLIP LIMIT|FAST|LSB TAPE TAPE TAPE FALL TAPE FALL TAPE TAPE TAPE TAPE LIVE|FLIP LIVE|LSB
.equ SLOW 480           # 38400 and 19200 baud
.word SLOW+0 6|W0 6|W1 6|W2 6|W3 TURN|6|W0 TURN|6|W1 TURN|6|W2 TURN|6|W3
.word SLOW+8 7|W0 7|W1 7|W2 7|W3 WATCH|14
.equ BOTH 243           # 19200 and 9600 baud
.word BOTH+0 TURN|7|W0 TURN|7|W1 TURN|7|W2 TURN|7|W3 8|W0 8|W1 8|W2 8|W3
.word BOTH+8 TURN|8|W0 TURN|8|W1 TURN|8|W2 TURN|8|W3 WATCH|15
.equ SIDES 506          # plain, turned around, plain
.word SIDES LSB LSB|3 LSB
.equ SLOWER 493         # 4800, 2400 and 1200 baud
.word SLOWER+0 17|W0 17|W1 17|W2 17|W3 18|W0 18|W1 18|W2 18|W3
.word SLOWER+8 19|W0 19|W1 19|W2 19|W3 WATCH|19
.equ LIMIT 0x100
.equ LAST 24            # a pass counts from here down to 1
.equ LIVE 0x40          # a round heard live, a bit of mode which only changes how a thread sends
.equ REST 6144          # so much silence at most goes on tape before a first edge

first:  mov z, 1                # a first edge starts a round
        jmp mark
hear:   mode                    # a mark is gone, so a new one is real time
        ld z, [TICKS]           # so many edges may pass until a silence or an ethernet frame
later:  mov x, REST
        st x, [QUIET]
mark:   mov h, still
        mark uio0
        rewind 1                # ethernet needs every clock
        mode tape limit
        mov q, REST
        do 1 { now: }
        fork 4
        add x, T0
        shl p, x, 5
        st p, [my+1]
        or pins, x, p
        do 1 { edge: get }      # a first wire moves
        cut
        mov x, moved
        jmp ether

begin:  mov x, live
        mov q, -1
        do 1 { edge: get }
        mark uio0
        rewind 1
ether:  mov h, x
        mov p, 4                # from one bit into next, past an edge between bits
        mov q, 3                # and an edge soon after
        do 16 { p: isflip ; edge: get } # a preamble has no edges between bits
        do 16 { p: isflip ; edge: get }
        mov h, begun
        do 16 stream { p: isflip ; edge: get }
        sync
begun:  mov h, x                # two ones in a row
        mode lsb tape limit inv_in      # first half of a bit is its inverse
        do 1 { edge: }
        mov z, 7
head:   do 16 { p: ; edge: get }
        st io, [my+z+7]
        dec z, head
        ld x, [my+9]            # end of a sender and a type, which are equal
        ld y, [my+8]            # if a steady clock came here
        sub x, y
        claim x != 0
        mov y, 5
        jal z, name
        mov z, 7
        jal y, tell
live:   mode tape limit
        mark uio0
        rewind 8                # rest of a frame needs no exact clocks
        mov h, begin
        mov q, 30
skip:   do 16 { edge: }         # until this frame ends
        jmp skip

moved:  dec z, later
        ld z, [ROUND]
round:  mov h, hear
        st z, [ROUND]
        ld q, [z+MODES]
        bset q, 6, play         # tape cuts long rests, so a slow byte is heard live
        rewind 32
        bclr q, 14, play
        rewind 8                # samples of a fast uart lie closer than 32 clocks
play:   mov mode, q
        do 1 { now: }           # time counts from here
        mov h, next
        ld z, [z+WHERE]
        st z, [NAME]            # all 13 share one name, and a copy an i2c guess makes finds none in its page
        fork 13
        st q, [my+8]
        add z, x
        ld x, [z]
        shr z, 12
        ld y, [z+STARTS]
        shr pins, x, 5          # in is data, ck is clock
        and z, x, 31
        ld p, [z+RATES]
        bclr x, 14, watch
        and q, 0x8000           # an inverted uart or an spi which samples on a fall
        or x, q
        st x, [my+1]
        jr y
watch:  ld z, [TICKS]
tick:   do 1 { p: }
        bset stat, 4, next      # no guess is left
        dec z, tick
over:   cut
next:   ld z, [ROUND]
        ld x, [TICKS]
down:   dec z, long
        mov z, LAST             # a next pass takes twice as much time
        shl x, 1
        bset x, 10, long
        st x, [TICKS]
long:   ld y, [z+WHERE]
        shr y, 8                # low 4 bits tell how long a pass has to be for this round
        shr y, x, y
        bne y, 0, round
        jmp down

mine:   ld y, [NAME]
        shr y, 12
name:   ld x, [ROUND]           # y is a name, told once
        beq x, 0, known
        claim y < 10            # jtag adds 8 or more if an id was none
        cut
        push 1, y
        ld x, [my+1]
        push 1, x
        st zero, [ROUND]
known:  jr z

right:  bge y, 64, sync         # a uart
        mov z, text
whole:  mov h, z                # tells a name, then goes on at z from our mark
        jal z, mine
        rewind 8
        fail                    # nobody else is left, so this goes to h

usb:    mov q, 20               # half a bit
        ld p, [QUIET]
        shr p, 4                # 9 bits of silence in mid traffic
        do 1 { high: }
apart:  mode tape
        mov p, 40
low:    do 1 { fall: ; q: get }
        bclr io, 0, low         # both lines go low where a packet ends
        mode lsb nrzi sync stuff=6 tape
        do 7 { p: get ispair }  # rest of a sync
        claim io == 64
        do 8 { p: get ispair }  # a pid
        mov z, io
        shr x, z, 4             # upper half inverts its lower half
        xor x, z
        and x, 15
        claim x == 15
        st z, [my+2]
        jal z, mine
        mov h, apart
        ld x, [my+2]
        or x, 0x8000
bytes:  push 1, x
        do 8 { p: get ispair }  # until both lines go low
        mov x, io
        jmp bytes

debug:  mov y, 0
        jmp ones
three:  mov y, 3
ones:   add y, 1                # swd and jtag both begin with ones
        do 1 { rise: get }
        bset io, 0, ones
        blt y, 6, debug
        bclr y, 15, zeros
        and y, 0xff8            # these came behind an id, and three or more leave no name
        or y, 6
        jal z, name
        mov h, scan
        mov z, 2
        jal y, tell
zeros:  do 1 { rise: get }      # then come zeros and a one
        bclr io, 0, zeros
        do 2 { rise: get }
        mov x, io
        beq x, 0, jtag
        beq x, 2, zeros
        beq x, 3, three
        do 5 { rise: get }
        bne io, 5, debug        # swd reads an id
        blt y, 40, debug        # after 50 ones
        mov x, 0x25
        mov q, 1                # one good request is enough here
        jmp asked

lost:   bset stat, 4, reset     # a name is out
        mov q, 4                # good requests in a row a running session needs
reset:  do 1 { rise: get }      # a line reset or a switch word
        bset io, 0, reset
swd:    mode tape
        do 1 { rise: get }
        bclr io, 0, swd
        do 7 { rise: get }      # rest of a request
        mov x, io
        and y, x, 3
        bne y, 1, lost          # stop is low and park is high
        par y, x, 0x7c
        bne y, 0, lost
asked:  do 4 { rise: get }
        mov y, io
        beq y, 12, ok           # a pull up holds one clock without an owner
        bne y, 4, lost
        bne q, 1, lost
ok:     st x, [my+4]
        mode lsb tape
        bset x, 5, read
        do 1 { rise: }          # turnaround before a write
read:   do 16 { rise: get }
        mov x, io
        st x, [my+9]
        do 16 { rise: get }
        mov y, io
        st y, [my+8]
        xor x, y
        par x, x, -1
        do 1 { rise: get }
        xor x, x, io
        bne x, 0, lost
        ld x, [my+4]
        bclr x, 5, wrote
        do 1 { rise: }          # turnaround after a read
        bne x, 0x25, wrote
        ld y, [my+9]
        bclr y, 0, lost         # an id has a one here
wrote:  dec q, swd
        mov q, 1
        mov y, 7
        jal z, name
        ld x, [my+4]
        mov z, 2
        mov y, swd
        jmp flag

jtag:   mode lsb tape           # select, capture, shift
        ld x, [my+1]
        shr y, x, 5
        or guard, y, 96         # tms stays low
        and x, 31
        and y, 0x3e0
        or pins, x, y           # y is above 5 for a next look at ones
        do 16 { rise: get ; fall: issame }
        mov x, io
        st x, [my+9]
        do 14 { rise: get ; fall: issame }
        mov z, io
        guard off               # tms may rise as this clock falls
        do 2 { rise: get }
        shl q, io, 14
        or z, q
        st z, [my+8]
        bset stat, 4, upper     # a name is out, so tell each id
        rev x, x, 8             # an id begins with a one, and no maker has number 0 or 127
        blt x, 129, over        # so our other data wire gets its turn at once
        beq x, 255, over
upper:  claim z != 0            # nor does an id end in zeros
        mov y, 0x8004           # ones on tms tell if this was an id
scan:   guard off
        ld x, [my+1]
        shr pins, x, 5
        jmp ones

idle:   ld y, [QUIET]
        beq y, 0, starts        # a first frame needs no silence on tape
can:    mode tape
        shl p, 3
        do 1 { high: }          # eight bits of silence
        shr p, 3
starts: shr z, p, 2
        sub q, p, z             # sample at three quarters
        mode tape stuff=5 same sync
        do 1 { fall: ; q: get is0 }
        mov x, io               # 0, an empty crc
        do 2 { p: get }
        mov z, io
        rev y, z, 8
        crc y, 8, slot1
        shl z, 9
        st z, [my+2]
        do 16 { p: get }
        mov y, io               # 9 bits of id, remote, wide, reserved, length
        st y, [my+3]
part:   rev z, y, 16
        crc z, 8, slot1
        shr z, 8
        crc z, 8, slot1
        bclr y, 5, whose
        mov z, 4                # an id of 29 bits has 20 bits more here
four:   do 1 { p: get }
        crc io, 1, slot1
        dec z, four
        do 16 { p: get }        # which end like those before
        mov y, io
        jmp part
whose:  and z, y, 15
        bclr y, 6, sized
        mov z, 0                # a remote frame has no data
sized:  st z, [my+4]
        claim z < 9             # so no byte lands in a page of another copy
        beq z, 0, sum
body:   do 8 { p: get }
        mov y, io
        st y, [my+z+7]
        rev y, y, 8
        crc y, 8, slot1
        dec z, body
sum:    do 16 { p: get }        # 15 bits, then a one, so no steady wave passes as a frame of zeros
        rev y, io, 16
        xor x, y
        xor x, 0x8000
        claim x == 0
        jal z, mine
        mov h, can
        ld y, [my+3]
        shr z, y, 7
        ld x, [my+2]
        or x, z                 # first 11 bits of an id
        bclr y, 5, short
        or x, 0x4000            # and 18 more came
short:  ld z, [my+4]
        mov y, can
flag:   or x, 0x8000            # a first word of a message, then z more
        push 1, x
        beq z, 0, back
tell:   ld x, [my+z+7]
        push 1, x
        dec z, tell
back:   jr y

ps2:    mov z, 2                # keys needed
        ld p, [QUIET]           # 0 or 100 us, which is longer than half of a clock
key:    do 1 { high: ; fall: is0 }
        mov p, 3300             # 55 us, more than half of a clock
        mov q, 3600             # no half of a clock lasts 60 us
        mode lsb tape limit
        do 1 { rise: }
        mov y, t
        do 10 { fall: get ; rise: issame }
        mov x, io
        claim x set 9
        par x, x, 0x1ff
        claim x == 1
        sub x, t, y             # clock runs at 9.2 to 18.3 khz
        claim x set 15
        ld mode, [my+8]
        dec z, key
        jal z, whole
typed:  ld p, [QUIET]
keys:   do 1 { high: ; fall: is0 }
        mov p, 3300
        do 8 { fall: get }
        push 1, io
        do 2 { fall: }
        jmp keys

i2c:    mov y, 8                # eight answered bytes, or an end once bytes and ends add up to 3
seek:   ld pins, [my+1]         # in is scl, ck is sda
look:   do 1 { fall: get }
        bclr io, 0, look
        do 1 { p: get }
        bclr io, 0, look        # sda fell while scl stayed high
begins: ld z, [my+1]
        shr pins, z, 5
        do 1 { now: get }
        bset io, 0, seek        # a message ended here, so look for a next one
        do 1 { fall: issame }   # sda rests until scl falls
        do 9 { rise: get ; fall: issame }
        mov x, io
        claim x >= 32           # no device has an address below 8
        bset x, 0, seek         # nobody answered
more:   fork 2                  # a message ends here or goes on for a byte
        st z, [my+1]            # a new copy has a page of its own
        beq x, 1, ends
        do 8 { rise: get ; fall: issame }
        mov x, io
        do 1 { rise: get ; fall: }      # some buses stop within this clock
        bset io, 0, ends        # nobody answered, so a message has to end
        beq x, 0, more          # a quiet wire proves nothing
        dec y, more
named:  jal z, whole
rest:   ld pins, [my+1]
        do 1 { fall: is1 ; p: is1 }     # sda may also change as scl falls
once:   ld x, [my+1]
        shr pins, x, 5
        mov h, ended
        do 1 { now: get }       # sda is low after a start
        or z, io, 0x8000
item:   do 9 { fall: issame ; rise: get }       # a word is whole before a stop within its last clock
        jal y, out
        jmp item
ended:  mov h, rest
        do 1 { now: get }       # sda moved while scl was high
        bset io, 0, rest        # stop
        jmp once                # start again
ends:   do 1 { rise: }
        mov pins, z
        and z, 31
        or guard, z, 64         # scl stays high
        do 1 { edge: }          # while sda moves
        guard off
        sub y, 1
        blt y, 6, named
        jmp begins              # a next message may begin with this edge

spi:    mov y, 3                # frames needed, but two are fine if a first one is long
        ld x, [QUIET]
        bne x, 0, bits          # in mid traffic a first byte counts without a look at select
        dec y, gap              # from rest two frames are enough
bits:   do 7 { rise: get ; fall: issame }
        mov x, io
        do 1 { rise: }
        beq x, 0, gap           # a quiet wire proves nothing
        beq x, 127, gap
        dec y, two
enough: jal z, whole
words:  jal z, fell
        mov z, 0x8000
        mov y, eight
eight:  do 8 { rise: get }
out:    or z, z, io
        push 1, z
        mov z, 0
        jr y
two:    bne y, 1, gap
        bge q, 8191, enough     # select stayed low for so long behind a first byte
gap:    mov z, bits
fell:   guard off               # goes on at z once a frame begins
        ld x, [my+1]
        shr q, x, 10
        and q, 31
        shl x, 5
        or pins, x, q           # in is clock, ck is select
        mode tape
        mov p, 1
        mov q, t
        do 1 { high: get }
        sub q, t, q
        do 1 { fall: issame }   # a clock rests between frames
        ld x, [my+1]
        shr pins, x, 5          # in is data, ck is clock
        or guard, x, 96         # select stays low for a whole byte
        ld mode, [my+8]
        jr z

sync:   jal z, mine             # in midst of traffic
        mov h, hush             # a rest tells where a next byte begins
hush:   add y, 1                # y is 1 here, and without a rest in 255 tries
        bclr y, 8, pause        # 8 good bytes in a row tell this as well
byte:   do 1 { fall: }
start:  do 1 { q: is0 ; p: is0 }
        do 16 { p: get }
        mov x, io
        do 2 { p: get }
        bne io, 3, miss         # no stop bit
        shl z, x, 1
        xor z, x                # where a level flips, from a start bit on
        and x, z, 0xaaaa
        bne x, 0, miss          # inside a bit
        shr x, z, 2
        beq x, 0x1555, byte     # a clock may look like this byte
        beq x, 0x55, byte       # or like these where it stops
        beq x, 5, byte
        and x, z
        beq x, 0, byte          # no bit stands alone, so a slower rate fits too
        ld x, [my+8]
        xor x, z
        beq x, 0, byte          # a steady wave gives one byte again and again
        st z, [my+8]            # which held a mode, and each mode has a bit no such byte has
        add y, 2
        bset z, 0, odd
        or y, 1                 # text upside down has odd bytes only, and so has a clock
odd:    bset y, 5, proven
        bclr y, 4, byte
        blt p, 125, byte        # data of a fast bus passes for 8 bytes in a row at times
proven: bset stat, 4, text      # a name is out, so tell what comes from here on
        bge y, 64, twice        # in midst of traffic
        blt p, 300, right       # a long silence came first, so its level is known
twice:  bclr y, 0, rests        # odd bytes only, so just a rest can tell its level
        cut                     # same bytes may also fit upside down, so look for such a reading
        mov h, amid
        bge p, 4096, amid       # a slow round began behind our mark
        rewind 8
        jmp both
amid:   mov y, 65               # our tape has lost these bytes, so hear new ones
both:   ld z, [my+1]
        fork 6
        beq x, 0, rests
        shr z, 15               # five copies turn our wire around, and one of any five edges
        ld mode, [z+SIDES+1]    # in a row begins a byte
leap:   do 1 { fall: }
        dec x, leap
clean:  mov z, 128              # so many bytes of text upside down count as text
text:   do 1 { fall: ; p: is0 }
        do 8 { p: ; p: get }
        do 1 { p: ; p: is1 }
        mov x, io
        bset stat, 4, print
        bclr x, 0, clean        # text has a low top bit, so this one is high
        bge x, 0xef, clean      # and characters 0 to 8 are no text
        dec z, text
        fail
print:  push 1, x
        jmp text
rests:  mov z, 170              # 204 bytes
calm:   do 12 { p: ; p: get }   # no byte holds one level for so long
        mov x, io
        bset stat, 4, right     # no copy is left
        beq x, 4095, right      # our wire rests at its own level
        beq x, 0, upset         # or upside down
        dec z, calm
upset:  bset y, 0, over
        fail                    # rivals may be right
pause:  do 10 { p: is1 ; p: is1 }       # no byte holds a wire high for so long
        jmp text

uart:   mov q, -1
        do 1 { edge: get }      # a silent wire ends its guess after 1.1 ms
        shr z, x, 15
        ld mode, [z+SIDES]      # without limit
        shr q, p, 2             # samples at one and three quarters of each bit
        shr p, 1
        ld y, [QUIET]           # bits 5 to 1 count good bytes in a row, bits 9 to 6 wrong ones
        xor z, io
        bset z, 0, start        # and bits above are 0 if all wires were silent before our mark
miss:   bge p, 300, wrong       # silence before our mark may be part of a slow byte
        claim y >= 64           # a first edge begins a byte, so all bytes have to fit
wrong:  claim x != 0            # no stop bit after a byte of zeros, so this wire rests low
        or y, 63                # begin again at another edge
        add y, 1
        claim y clear 9
        jmp byte
still:  st zero, [QUIET]        # all wires were silent for so long
        mov x, 8                # so shorter rounds may name a sender again
        st x, [TICKS]           # and word 0 comes next
