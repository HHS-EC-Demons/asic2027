# s/pdif at 48 khz with 16 bit samples, start any of these
#   send   out uo0, queue 0 takes samples, left first, silence marked invalid fills any gap
#   hear   in ui0, either polarity, queue 1 gives samples, left first
# words 32 to 43 hold channel status to send, 48 to 59 channel status heard
# a cell is 9.765625 clocks, so net0 flips 64 times per 625 clocks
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

send:   wire out=net0           # wires start high
        do 1 { now: d0 }
        spawn port
        spawn fill
frame:  ld y, [HEAD]            # both sides go silent, or none
        ld z, [TAIL]
        sub y, z
        and y, 31
        mov z, 0
        blt y, 2, none
        mov z, 1
none:   st z, [my+1]
        ld y, [FRAME]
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
        mov q, 1                # not valid
        ld x, [my+1]
        beq x, 0, cells
        ld y, [TAIL]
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

ticks:  mode                    # 9 and 10 clocks per cell, spread so no edge strays half a clock
        wire out=net0
        mov p, 100
        mov q, 9
        do 1 { now: }
        do 1 { p: dflip }
        mov x, 3
        mov p, 10
turn:   do 1 { p: dflip ; p: dflip }    # 10 10 10 9
        do 1 { p: dflip ; q: dflip }
        do 1 { p: dflip ; p: dflip }
        do 1 { p: dflip ; q: dflip }
        do 1 { p: dflip ; p: dflip }
        do 1 { p: dflip ; q: dflip }
        do 3 { p: dflip }               # 10 10 10 10 9
        do 1 { p: dflip ; q: dflip }
        dec x, turn
        do 1 { p: dflip ; p: dflip }
        do 1 { p: dflip ; q: dflip }
        mov x, 3
        do 1 { p: dflip ; p: dflip }
        do 1 { p: dflip ; q: dflip }
        do 3 { p: dflip }
        do 1 { p: dflip ; q: dflip }
        jmp turn

# page holds this subframe, frame number, 1 for right, status word so far, odd ones, 1 for an inverted line
hear:   st zero, [my+5]
        st zero, [ERRS]
        mov x, 0x100
        st x, [my+1]            # no block start seen yet
        wire in=ui0 ck=ui0
        jmp find
lost:   idle
        ld x, [my+5]
        xor x, 3
        st x, [my+5]
find:   ld x, [my+5]
        mov mode, x
        mov p, 25               # only a preamble stays high for 3 cells
        do 1 { now: }
        do 1 { high: }
        mode lsb nrzi
        mov p, 136              # to middle of cell 16
        mov q, 5
        do 16 stream { p: get }
        mov p, 10
        mov z, 48
later:  dec z, later            # edges may move timing once cell 16 has passed
        mode lsb nrzi sync
        mov x, io
        mov x, io
        mov x, io
        mov x, io               # skip a right half that comes first
        and z, x, 255
        bne z, 0x96, begin
        mov x, io
        mov x, io
        mov x, io
sub:    mov x, io
begin:  and z, x, 255
        mov y, 1
        beq z, 0x96, side
        mov y, 0
        beq z, 0x36, side
        bne z, 0xc6, lost
        st zero, [my+1]
side:   st y, [my+2]
        shr x, 8
        jal y, pack
        st x, [my+4]
        mov x, io
        jal y, pack
        ld y, [my+4]
        xor y, x
        st y, [my+4]
        shr x, 4                # slots 8 to 11 lie below 16 bits
        st x, [my]
        mov x, io
        jal y, pack
        ld y, [my+4]
        xor y, x
        st y, [my+4]
        shl x, 4
        ld y, [my]
        or x, y
        st x, [my]
        mov x, io
        jal y, pack
        ld y, [my+4]
        xor y, x
        par y, y, 255
        beq y, 0, even
        ld y, [ERRS]
        add y, 1
        st y, [ERRS]
even:   shl y, x, 12
        ld z, [my]
        or y, z
        push 1, y
        ld y, [my+2]
        bne y, 0, sub
        ld z, [my+1]            # status comes one bit per frame, from its left half
        bge z, 192, sub
        shl x, 9
        and x, 0x8000
        ld y, [my+3]
        shr y, 1
        or y, x
        st y, [my+3]
        add x, z, 1
        st x, [my+1]
        and x, 15
        bne x, 0, sub
        shr z, 4
        st y, [z+HEARD]
        jmp sub

pack:   xor x, 0xffff           # odd cells hold inverse bits
        shr x, 1
        and x, 0x5555
        shr z, x, 1
        or x, z
        and x, 0x3333
        shr z, x, 2
        or x, z
        and x, 0x0f0f
        shr z, x, 4
        or x, z
        and x, 255
        jr y
