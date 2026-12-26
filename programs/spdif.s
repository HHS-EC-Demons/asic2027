# s/pdif at 48 khz with 16 bit samples, start any of these
#   send   out uo0, queue 0 takes samples, left first, silence marked invalid fills any gap
#   hear   in ui0, either polarity, queue 1 gives samples, left first
# words 32 to 43 hold channel status to send, 48 to 59 channel status heard
# a cell is 9.765625 clocks, so two threads share a clock of 625 per 64 cells on net0
.equ CELLS 0            # 4 bits as 8 cells, first cell lowest, 0 flips a line
.equ STATUS 32
.equ HEARD 48
.equ RING 64
.equ HEAD 80
.equ TAIL 81
.equ FRAME 82           # 0 to 191
.equ ERRS 83            # subframes heard with odd parity
.equ BLOCK 0xaac6       # preambles, then four zeros below a 16 bit sample
.equ LEFT 0xaa36
.equ RIGHT 0xaa96
.word CELLS 0xaa 0xa8 0xa2 0xa0 0x8a 0x88 0x82 0x80 0x2a 0x28 0x22 0x20 0x0a 0x08 0x02 0x00
.word STATUS 4 0x0200 2 0 0 0 0 0 0 0 0 0       # consumer, copy allowed, 48 khz, 16 bits
.word HEAD 0 0 0 0

send:   spawn port
        spawn fill
frame:  ld y, [FRAME]
        mov q, LEFT
        bne y, 0, left
        mov q, BLOCK
left:   jal p, half
        mov q, RIGHT
        jal p, half
        ld y, [FRAME]
        add y, 1
        blt y, 192, same
        mov y, 0
same:   st y, [FRAME]
        jmp frame

half:   push 2, q
        ld y, [TAIL]
        ld z, [HEAD]
        mov q, 1                # not valid
        xor x, y, z
        beq x, 0, cells
        mov z, y
        and z, 15
        ld x, [z+RING]
        add y, 1
        and y, 31
        st y, [TAIL]
        mov q, 0
cells:  and z, x, 15
        ld y, [z+CELLS]
        shl y, 8
        or y, 0xaa
        push 2, y
        shr z, x, 4
        and z, 15
        ld y, [z+CELLS]
        st y, [my]
        shr z, x, 8
        and z, 15
        ld y, [z+CELLS]
        shl y, 8
        ld z, [my]
        or y, z
        push 2, y
        ld z, [FRAME]
        shr z, 4
        ld y, [z+STATUS]
        ld z, [FRAME]
        shr y, y, z
        and y, 1
        shl y, 2
        or q, y                 # valid, user, status, then even parity
        par y, q, 7
        par z, x, 0xffff
        xor y, z
        shl y, 3
        or z, y, q
        ld y, [z+CELLS]
        shl y, 8
        shr z, x, 12
        ld x, [z+CELLS]
        or y, x
        push 2, y
        jr p

fill:   pull x, 0
room:   ld y, [HEAD]
        ld z, [TAIL]
        sub z, y, z
        and z, 31
        bge z, 16, room
        and z, y, 15
        st x, [z+RING]
        add y, 1
        and y, 31
        st y, [HEAD]
        jmp fill

port:   mode lsb nrzi
        wire ck=net0 out=uo0
        do 1 { now: d0 }
        pull io, 2
        spawn ticks
        do 16 stream { edge: put }
feed:   pull io, 2
        jmp feed

ticks:  mode                    # cells last 10 10 10 9 clocks, and once per 64 a 10 replaces a 9
        wire ck=net0
        mov q, 20
        mov p, 100
        do 1 { now: }
        spawn falls
        mov p, 90
        do 1 { p: }
rises:  mov p, 20
        do 1 { p: c1 ; q: c1 }
        mov p, 19
        do 15 { p: c1 ; q: c1 }
        jmp rises
falls:  do 1 { p: }
fall:   mov p, 20
        do 1 { p: c0 ; q: c0 }
        mov p, 19
        do 15 { p: c0 ; q: c0 }
        jmp fall

# page holds this subframe, frame number, 1 for right, status word so far, odd ones, 1 for an inverted line
hear:   st zero, [my+5]
        st zero, [ERRS]
        mov x, 0x100
        st x, [my+1]            # no block start seen yet
        mark ui0
        rewind 2                # falls behind while it computes, then catches up
        wire in=tape0 ck=tape0
        jmp find
lost:   idle
        ld x, [my+5]
        xor x, 3
        st x, [my+5]
find:   mov y, 0x2000           # mode tape
        ld x, [my+5]
        or y, x
        mov mode, y
        mov p, 25               # only a preamble stays high for 3 cells
        do 1 { now: }
        do 1 { high: }
        mode tape lsb nrzi sync
        mov p, 10
        mov q, 5
        do 13 { p: get }
        do 16 stream { p: get }
        mov x, io
        mov x, io
        mov x, io
        mov x, io
        mov x, io               # skip a right half that comes first
        and z, x, 255
        bne z, 0x96, begin
        mov x, io
        mov x, io
        mov x, io
