# stm8 end of a swim wire on uio0 with a pull up
# holds 256 bytes for addresses 0 to 255 at data words 256 to 511, and swim_csr for address 0x7f80
# in swim_csr 0x20 opens memory and 0x10 picks high speed
# queue 1 gives 1 each time a host wakes this port, and 2 for each system reset
.equ PERIOD 60000       # 1 ms
.equ UNIT 15            # 2 swim clocks of 125 ns, low part of a 1
.equ PACE 0             # end of a 1 to end of a 0
.equ LOOK 1             # start of a bit to its sample
.equ REST 2             # sample to next bit
.equ PACES 3
.equ LOOKS 5
.equ RESTS 7
.equ CSR 9
.equ VOID 10            # for an address with nothing there
.equ KIND 11
.equ LEFT 12
.equ PAGE 13
.equ SPOT 14
.equ FRAME 15
.equ IMG 256
.word PACES 135 45
.word LOOKS 64 34       # a 0 is low for 9 of 22 clocks or more, or for 5 of 10
.word RESTS 105 43
.word CSR 0

        wire in=uio0 ck=uio0 out=net0
        mode lsb inv_ck
        do 1 { now: d0 }
        spawn watch
        wire in=uio0 ck=uio0 out=uio0
        mode od lsb
        do 1 { now: dz ; rise: }
asleep: mov y, PERIOD           # 4 periods at 1 khz, 4 at 2 khz
        jal q, four
        mov y, PERIOD/2
        jal q, four
        mov x, 1
        push 1, x

# low for 128 clocks starts a port, again after each time its wire was low for 64
port:   guard off
        do 1 { now: dz }
        ld x, [CSR]
        and x, 0xef             # low speed
        st x, [CSR]
        jal q, pace
        mov h, port
        mov p, 600
        do 1 { high: }
        mov p, 128*UNIT/2
        do 1 { now: d0 ; p: dz }
        guard net0 high

wait:   sync
        do 1 { fall: }          # start bit 0
order:  ld p, [LOOK]
        do 4 { fall: ; p: get } # 3 bits of a command, parity
        mov x, io
        par z, x, 0xf
        jal q, answer
        beq z, 1, order
        beq x, 0xc, both
        beq x, 0xa, both
        bne x, 0, wait
        mov x, 2
        push 1, x
        jmp wait

both:   st x, [KIND]
        jal y, byte
        st x, [LEFT]
        jal y, byte
        shl x, 8
        st x, [PAGE]
        jal y, byte
        ld z, [PAGE]
        or x, z
        st x, [PAGE]
        jal y, byte
        or z, x, IMG
        ld y, [PAGE]
        beq y, 0, inside
        mov z, VOID
        bne y, 0x7f, set
        bne x, 0x80, set
        mov z, CSR
        jmp set
inside: ld x, [CSR]
        bset x, 5, set
        mov z, VOID
set:    st z, [SPOT]
        ld x, [KIND]
        beq x, 0xa, write

read:   ld z, [SPOT]
        mov x, 0
        beq z, VOID, none
        ld x, [z]
none:   jal q, step
        jal y, give
        ld x, [LEFT]
        bne x, 0, read
        jmp wait
write:  jal y, byte
        ld z, [SPOT]
        st x, [z]
        bne z, CSR, plain
        jal q, pace
plain:  jal q, step
        bne y, 0, write
        jmp wait

# moves to next address and leaves in y how many bytes stay
step:   ld z, [SPOT]
        add z, 1
        bset z, 8, fine
        mov z, VOID
fine:   st z, [SPOT]
        ld y, [LEFT]
        sub y, 1
        st y, [LEFT]
back:   jr q

pace:   ld x, [CSR]
        shr x, 4
        and z, x, 1
        ld x, [z+PACES]
        st x, [PACE]
        ld x, [z+LOOKS]
        st x, [LOOK]
        ld x, [z+RESTS]
        st x, [REST]
        jr q

# gets x and answers
byte:   sync
        do 1 { fall: }
begun:  ld p, [LOOK]
        do 9 { fall: ; p: get }
        mov x, io
        par z, x, 0x1ff
        jal q, answer
        beq z, 1, begun         # a host sends this one again
        rev x, x, 8
        jr y

# sends 1 for a z of 0 and goes on while this bit still leaves, or sends 0 and ends as a next start bit falls
answer: xor io, z, 1
        ld p, [REST]
        do 1 stream { p: d0 ; p: put }
        mov p, UNIT
        beq z, 0, back
        sync
        ld p, [PACE]
        do 1 { p: dz ; fall: }
        jr q

# sends x until a host answers 1
give:   rev x, x, 8
        par z, x, 0xff
        shl x, 1
        shl z, 9
        or x, z
        or x, 1                 # start bit
        st x, [FRAME]
again:  sync
        ld p, [PACE]
        do 1 { high: }
        ld x, [FRAME]
        mov q, UNIT
        mov z, 10
        do 1 { now: }
bit:    mov io, x
        do 1 { q: d0 ; q: put }
        shr x, 1
        dec z, more
        do 1 { p: dz ; fall: }  # start of an answer
        ld p, [LOOK]
        do 1 { p: get }
        bclr io, 0, again
        jr y
more:   do 1 { p: dz }
        jmp bit

# 4 periods of y clocks, each up to 62 us off, or this rise counts as a first one
four:   mov z, 4
turn:   mov x, t
        do 1 { fall: ; rise: }
        sub x, t, x
        sub x, y
        add x, PERIOD/16
        bge x, PERIOD/8, asleep
        dec z, turn
        jr q

# net0 is high while a wire is low for more than 64 clocks
watch:  mov p, 64*UNIT/2
        do 1 { high: d1 ; fall: d0 }
        jmp watch
