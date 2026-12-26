# lin 2.x responder for any rate from 1900 to 20000 baud, txd uo0, rxd ui0
# data word n says what to do for id n, zero to stay quiet, or bits 0 to 3 for 1 to 8 data bytes,
# bits 4 to 10 for their address, bit 14 for a classic checksum, bit 15 to send
# queue 1 gives an id after good data, plus 0x100 once sent, 0x200 bad checksum, 0x400 clash
.equ TICK 128           # clocks per count while a low pulse lasts

        wire in=ui0 ck=ui0 out=uo0
        do 1 { now: d1 }
hunt:   guard off
        idle
        mode lsb
        mov y, 0                # longest low pulse so far
pulse:  do 1 { fall: }
        mov x, t
        st x, [my]
        mov z, 0
count:  mov p, TICK
        mov h, rise
        guard ui0 high
low:    do 1 { p: }
        add z, 1
        jmp low
rise:   guard off
        beq z, 0, pulse
        blt z, 4095, fits
        mov z, 4095
fits:   shl x, z, 3
        add x, z
        add x, z
        sub x, y, x
        blt x, 4096, meas       # only a start bit after a break is ten times shorter
        mov y, z
        jmp pulse

meas:   mov h, hunt             # time four pairs of bits in 0x55
        mode lsb limit
        mov q, 0xffff
        mov y, 0
        mov z, 4
pair:   ld p, [my]
        do 1 { fall: }
        mov x, t
        st x, [my]
        sub x, p
        shr x, 2
        add y, x
        dec z, pair
        shr p, y, 2             # half a bit
        do 1 { rise: }
        mode lsb
        jal q, hear
        par y, x, 0x57
        bne y, 0, hunt
        par y, x, 0xba
        bne y, 1, hunt
        mov y, x                # checksum starts from id
        and z, x, 0x3f
        st z, [my]
        ld x, [z]
        beq x, 0, hunt
        bclr x, 14, enh
        mov y, 0
enh:    shr z, x, 4
        and z, 0x7f
        and q, x, 15
        st q, [my+1]
        bclr x, 15, take

        do 2 { p: }
more:   ld x, [z]
        add z, 1
        add y, x
        jal q, say
        ld x, [my+1]
        sub x, 1
        st x, [my+1]
        bne x, 0, more
        jal q, fold
        jal q, say
        ld x, [my]
        or x, 0x100
tell:   push 1, x
        jmp hunt
clash:  do 1 { now: d1 }
        ld x, [my]
        or x, 0x400
        jmp tell

take:   st z, [my+2]
        mov z, 8                # bytes wait in a private page for a good checksum
keep:   jal q, hear
        st x, [my+z]
        add z, 1
        add y, x
        ld x, [my+1]
        sub x, 1
        st x, [my+1]
        bne x, 0, keep
        jal q, hear
        add y, x
        jal q, fold
        bne x, 0, bad
        mov y, z                # end of kept bytes
        ld q, [my+2]
        mov z, 8
copy:   ld x, [my+z]
        add z, 1
        st z, [my+1]
        mov z, q
        st x, [z]
        add q, 1
        ld z, [my+1]
        sub x, y, z
        bne x, 0, copy
        ld x, [my]
        jmp tell
bad:    ld x, [my]
        or x, 0x200
        jmp tell

say:    mov h, clash
        shl x, 1
        or x, 0x200
        mov io, x
        do 10 { p: put ; p: isout }
        jr q

hear:   mov h, begin
        guard ui0 low
        do 16 now { p: ; p: }
        jmp hunt                # 16 quiet bits
begin:  guard off
        mov h, hunt
        do 1 { p: is0 }
        do 8 { p: ; p: get }
        mov h, wrong
        do 1 { p: ; p: is1 }
        mov x, io
        jr q
wrong:  mov x, io               # a break may cut in, so keep counting its low time
        bne x, 0, hunt
        shr z, p, 7
        shl x, z, 4
        add x, z
        add x, z
        add z, x
        mov y, 0
        jmp count

fold:   shr x, y, 8             # sum with carries added back, then inverted
        and y, 0xff
        add y, x
        shr x, y, 8
        add x, y
        and x, 0xff
        xor x, 0xff
        jr q
