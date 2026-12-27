# tlc5620 with 4 outputs, clk ui0, data ui1, load ui2, ldac ui3
# queue 1 gives an output when a new value reaches it, 2 bits of output, 1 of range and 8 of value
.equ BITS 0             # last 16 bits sent
.equ HELD 1             # 4 words loaded so far
.equ SHOWN 5            # 4 words on outputs
.word BITS 0 0 0 0 0 0 0 0 0

        spawn load
        spawn ldac
        wire in=ui1 ck=ui0
bit:    do 1 { fall: get }
        shl x, 1
        or x, io
        st x, [BITS]
        jmp bit

load:   wire ck=ui2
        mov p, 16               # last bit is in memory by then
pulse:  do 1 { fall: }
        mov q, pins
        do 1 { p: }
        ld x, [BITS]
        and x, 0x7ff
        shr z, x, 9
        st x, [z+HELD]
        bset q, 11, pulse       # ldac is high, so outputs stay
        jal q, show
        jmp pulse

ldac:   wire ck=ui3
        mov p, 30               # ldac may fall as load rises
wait:   do 1 { fall: ; p: }
        jal q, show
        jmp wait

show:   mov z, 0
each:   ld x, [z+HELD]
        ld y, [z+SHOWN]
        xor y, x
        beq y, 0, same
        st x, [z+SHOWN]
        push 1, x
same:   add z, 1
        bne z, 4, each
        jr q
