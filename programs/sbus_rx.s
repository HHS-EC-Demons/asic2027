# sbus receiver on ui0, inverted 100 kbaud 8e2, 25 byte frames
# data words 0 to 15 hold 16 channels, word 16 flags, word 17 counts good frames, irq rises after each
# one thread checks bytes and flips net0 at each channel bit, another cuts those bits into words of 11
.equ BIT 600

        wire in=ui0 ck=ui0 out=net0
        do 1 { now: d0 }
        mov x, 0
        st x, [17]
        st x, [my]              # channel bytes still to come
        spawn cut11
        jmp hunt

bad:    ld x, [my]              # flip net0 for bits that never came, so words stay in step
        beq x, 0, hunt
        mov y, 0
        st y, [my]
        mov p, 8
flush:  do 8 now { p: dflip }
        dec x, flush
hunt:   idle
        mode lsb inv_in inv_ck
        mov p, BIT/2
        mov q, BIT*2
        mov h, hunt
        guard ui0 high
        do 16 now { p: ; p: }   # a gap comes before each frame
        guard off
        wire in=ui0 ck=ui0
        mov h, bad
        do 1 { fall: }
        jal z, first
        bne x, 0x0f, hunt
        mov x, 22
        st x, [my]
        wire in=ui0 ck=ui0 out=net0
chan:   jal z, byte
        ld x, [my]
        bne x, 0, chan
        wire in=ui0 ck=ui0
        jal z, byte
        st x, [my+1]
        jal z, byte
        bne x, 0, hunt
        mov z, 0
copy:   ld x, [z+32]
        st x, [z]
        add z, 1
        bne z, 16, copy
        ld x, [my+1]
        st x, [16]
        ld x, [17]
        add x, 1
        st x, [17]
        irq
        jmp hunt

byte:   mode lsb inv_in inv_ck limit    # next byte must follow within two bits
        do 1 { fall: }
first:  do 1 { p: is0 }
        do 8 { p: ; p: get dflip }
        ld x, [my]
        beq x, 0, keep
        sub x, 1
        st x, [my]
keep:   mov x, io
        do 3 { p: ; p: get }
        par y, x, 0xff
        xor y, io, y
        bne y, 6, bad           # parity bit, then two stop bits
        jr z

cut11:  wire in=ui0 ck=net0
        mode lsb inv_in
        mov z, 0
        do 11 stream { edge: get }
word:   mov x, io
        st x, [z+32]
        add z, 1
        and z, 15
        jmp word
