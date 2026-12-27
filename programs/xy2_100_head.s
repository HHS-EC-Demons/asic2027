# xy2-100 scan head, clk ui0, sync ui1, x ui2, y ui3, status uo0
# queue 1 gives each new x and queue 2 each new y, words 0 and 1 keep last ones
.equ POS 0
.equ BAD 2              # frames with wrong parity or another kind, for x and y
.equ STATUS 4           # 20 bits which answer every frame, 10 in each word
.word POS 0x8000 0x8000 0 0 0 0

        spawn status
        mov z, 0
        wire in=ui2 ck=ui0
        spawn axis
        mov z, 1
        wire in=ui3 ck=ui0

axis:   idle
        mov h, last
        guard ui1 low
        do 1 stream { fall: }
        sync                    # until last bit of a frame
last:   mov h, first
        guard ui1 high
        do 1 stream { fall: }
        sync                    # until first bit of next one
first:  guard off
        do 10 stream { fall: get }
frame:  mov x, io
        mov y, io
        mov q, pins
        bset q, 9, axis         # sync is not low, so this frame had another length
        par p, x, 0x3ff
        par q, y, 0x3ff
        xor p, q
        bne p, 0, bad
        shr p, x, 7
        bne p, 1, bad
        shl x, 9
        shr y, 1
        or x, y
        ld y, [z+POS]
        xor y, x
        beq y, 0, frame
        st x, [z+POS]
        beq z, 1, two
        push 1, x
        jmp frame
two:    push 2, x
        jmp frame
bad:    ld x, [z+BAD]
        add x, 1
        st x, [z+BAD]
        jmp frame

status: idle
        mov h, begin
        wire ck=ui0 out=uo0
        guard ui1 low
        do 1 stream { fall: }
        sync
begin:  guard off
        ld io, [STATUS]
        do 10 stream { rise: put }
more:   ld io, [STATUS+1]       # goes on as a frame ends, except for first one
        mov q, pins
        bset q, 9, status
        ld io, [STATUS]
        jmp more
