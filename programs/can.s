# can 2.0 a and b node, rx ui0, tx uo0
# queue 0 takes frames to send, queue 1 gives frames heard, queue 2 gives 0 per frame sent, 1 if dropped
# a frame is its length, plus 0x10 for remote, plus 0x20 for extended, then id, then a word per byte
# an extended id takes two words, high 13 bits first
# polynomial slot 1 must hold 0x4cd1, which is crc 15 for low bit first
.equ BIT 0              # clocks per bit, 0 finds it
.equ RATES 0
.equ BUSY 8             # not 0 while this chip sends or still looks for a rate
.equ ERRS 9             # grows by 8 per failure, shrinks by 1 per frame sent
.equ RATE 10            # clocks per bit in use
.word RATES 60 75 120 240 480 600 720 1200
.word BUSY 1 0 0

        pin uo0, high
        mov p, BIT
        wire in=ui0 ck=ui0 out=uo0
        spawn send
        mov y, 0
        bne p, 0, known
find:   mov y, 0
split:  fork 8                  # one copy per rate, all silent
        add z, x, RATES
        ld p, [z]
known:  shr z, p, 2             # sample at 11 sixteenths
        sub q, p, z
        shr z, p, 4
        sub q, z
        st p, [my+15]
        st zero, [my+14]        # sender not started
        bne y, 0, sof
        mov y, BIT
        beq y, 0, quiet
        jal y, join

quiet:  mode                    # wait for ten high bits
        ld p, [my+15]
        mov z, 130              # more low bits than any frame has
        do 1 { now: }
again:  mov y, 10
one:    do 1 { p: get }
        mov x, io
        bne x, 0, high1
        dec z, again
        jmp hush
high1:  dec y, one
        ld y, [my+14]
        bne y, 0, sof
        bne p, 1200, sof
        cut                     # silence at a slowest rate, so every rate starts afresh
        mov y, 1
        jmp split
sof:    mov h, sof
        mode lsb stuff=5 same sync
        do 1 { fall: ; q: get is0 }
        mov h, error
        mov y, io
        do 13 { p: get }
        mov y, io               # id, rtr, ide, first bit lowest
        st y, [my+0]
        mov x, 0
        bset y, 12, long
        shl z, y, 6             # zeros in front leave an empty crc alone
        crc z, 8, slot1
        shr z, 8
        crc z, 8, slot1
        do 5 { p: get }
        shr y, 10
        mov z, io
        shl z, 3
        or y, z
        jmp ctrl
long:   do 1 { p: get }
        mov z, io
        shl z, 15
        shl y, 2
        or z, y
        st z, [my+1]
        crc z, 8, slot1
        shr z, 8
        crc z, 8, slot1
        do 16 { p: get }
        mov z, io
        st z, [my+2]
        crc z, 8, slot1
        shr z, 8
        crc z, 8, slot1
        do 8 { p: get }
        mov y, io
ctrl:   st y, [my+3]            # last id bit, rtr, two others, length
        crc y, 8, slot1
        shr z, y, 4
        rev z, z, 4
        blt z, 9, fits
        mov z, 8
fits:   bclr y, 1, body
        mov z, 0
body:   st z, [my+12]
        beq z, 0, tail
data:   do 8 { p: get }
        mov y, io
        crc y, 8, slot1
        rev y, y, 8
        st y, [my+z+3]
        dec z, data
tail:   do 15 { p: get }
        mov y, io
        xor x, y                # 0 if both sides agree
        mode
        bne x, 0, wrong
        cut                     # a good crc settles which rate is right
        ld y, [my+14]
        bne y, 0, whose
        jal y, join
whose:  ld y, [BUSY]
        bne y, 0, mute
        do 1 { p: is1 }         # crc delimiter
        sub p, q
        do 1 { p: d0 }          # ack
        ld p, [my+15]
        do 1 { p: d1 }
        do 1 { q: is1 }
        jmp eof
mute:   do 1 { p: is1 }
        do 1 { p: }
        do 1 { p: is1 }
eof:    do 6 { p: is1 }
        ld y, [BUSY]
        bne y, 0, sof           # own frame

        ld x, [my+0]
        ld y, [my+3]
        shr z, y, 4
        rev z, z, 4
        and y, 2
        shl y, 3
        or z, y
        shr y, x, 12
        shl y, 5
        or z, y
        push 1, z
        rev y, x, 11
        bclr x, 12, short
        shl y, 2
        ld z, [my+1]
        shr z, 15
        shl z, 1
        or y, z
        ld x, [my+2]
        rev x, x, 16
        shr z, x, 15
        or y, z
        push 1, y
        shl y, x, 1
        ld z, [my+3]
        and z, 1
        or y, z
short:  push 1, y
        ld z, [my+12]
        beq z, 0, sof
give:   ld y, [my+z+3]
        push 1, y
        dec z, give
        jmp sof

wrong:  do 3 { p: }             # flag a bad crc after ack delimiter
error:  ld y, [BUSY]
        bne y, 0, hush
        mode
        sub p, q
        do 1 { p: d0 }          # six low bits tell every node
        ld p, [my+15]
        shl y, p, 1
        shl p, 2
        add p, y
        do 1 { p: d1 }
        jmp quiet
hush:   ld y, [my+14]
        bne y, 0, quiet
        mov h, find             # last copy to fail starts over
        fail

join:   st p, [RATE]
        st p, [my+14]
        st zero, [BUSY]
        push 3, p               # a sender starts once it knows a rate
        push 3, q
        jr y

# sender, page holds id, more id, last id bits, crc, bytes, control bits, count, sample point, bit
send:   pull p, 3
        pull q, 3
        st p, [my+15]
        st q, [my+14]
take:   pull z, 0
        pull y, 0
        mov x, 0
        st z, [my+13]
        bset z, 5, wide
        rev y, y, 11
        bclr z, 4, plain
        or y, 0x800
plain:  st y, [my+0]
        mov z, 13
        jal p, feed
        jmp ctl
wide:   shr z, y, 2
        rev z, z, 11
        or z, 0x1800
        st z, [my+0]
        shl y, 14
        pull z, 0
        st z, [my+2]
        shr z, 2
        or y, z
        rev y, y, 16
        st y, [my+1]
        ld z, [my+2]
        rev z, z, 2
        ld y, [my+13]
        and y, 0x10
        shr y, 2
        or z, y
        st z, [my+2]
        ld y, [my+0]
        mov z, 13
        jal p, feed
        ld y, [my+1]
        mov z, 16
        jal p, feed
        ld y, [my+2]
        mov z, 4
        jal p, feed
ctl:    ld z, [my+13]
        rev y, z, 4
        shl y, 1
        st y, [my+12]
        mov z, 5
        jal p, feed
        ld z, [my+13]
        and y, z, 15
        blt y, 9, room
        mov y, 8
room:   bclr z, 4, count
        mov y, 0
count:  st y, [my+13]
        beq y, 0, done
        mov z, y
more:   pull y, 0
        rev y, y, 8
        crc y, 8, slot1
        st y, [my+z+3]
        dec z, more
done:   st x, [my+3]

go:     ld p, [my+15]
        mov q, p
        shl y, p, 3
        shl p, 1
        add p, y
        wire in=ui0 ck=ui0
        mode lsb stuff=5 same limit
        mov io, 0
        do 1 { now: put }       # counts a start bit, drives nothing
        wire in=ui0 ck=ui0 out=uo0
        do 1 { high: }          # ten quiet bits
        mov h, start
        do 1 { fall: }          # join a start bit, or make one after a bit
start:  pin uo0, low
        ld q, [my+14]
        ld p, [my+15]
        sub p, q
        st p, [BUSY]
        mov h, lost
        ld x, [my+0]
        mov io, x
        do 13 { q: isout ; p: put }
        bclr x, 12, base
        ld io, [my+1]
        do 16 { q: isout ; p: put }
        ld io, [my+2]
        do 4 { q: isout ; p: put }
base:   mov h, bad              # nobody else may send from here on
        ld io, [my+12]
        do 5 { q: isout ; p: put }
        ld z, [my+13]
        beq z, 0, sum
byte:   ld io, [my+z+3]
        do 8 { q: isout ; p: put }
        dec z, byte
sum:    ld io, [my+3]
        do 15 { q: isout ; p: put }
        mode
        do 1 { q: isout ; p: d1 }
        do 1 { q: is1 ; p: }    # crc delimiter
        do 1 { q: is0 ; p: }    # ack
        do 8 { q: is1 ; p: }    # its delimiter and end of frame
        st zero, [BUSY]
        ld y, [ERRS]
        beq y, 0, sent
        sub y, 1
        st y, [ERRS]
sent:   push 2, zero
        jmp take

lost:   pin uo0, high
        st zero, [BUSY]         # receiver side hears winner to its end
        jmp go

bad:    do 1 { p: d0 }
        mode
        ld p, [my+15]
        shl y, p, 1
        shl p, 2
        add p, y
        do 1 { p: d1 }
        st zero, [BUSY]
        ld y, [ERRS]
        add y, 8
        st y, [ERRS]
        blt y, 256, go
        st zero, [ERRS]         # bus off, drop this frame
        mov y, 1
        push 2, y
        jmp take

feed:   crc y, 1, slot1
        shr y, 1
        dec z, feed
        jr p
