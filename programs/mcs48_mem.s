# 1 kbyte of program memory on an 8048 bus, d0 to d7 uio0 to uio7, a8 ui0, ale ui1, psen ui2, a9 ui3
# answers while a10 on ui4 is low, 0.7 us after ale falls and once psen is low
# words 0 to 511 hold these bytes, byte n in a low half and byte n + 512 in a high half

        mode lsb
        pin net1, low
        mov p, 1
        mov z, 7
more:   spawn wires
        dec z, more
top:    mov h, miss
        wire ck=ui1
        do 1 { fall: }
        mov z, pins             # ale is bit 9 and low, so 9 bits of address are left for ld
        ld y, [z]
        bset z, 12, top
        bclr z, 11, low
        shr y, 8
low:    wire in=ui2 ck=net1 out=net0
go:     mov io, y
        do 8 stream { now: put c1 is0 }
        mov io, y               # goes to miss if psen was high
        bset y, 0, one
        pin uio0, low
        jmp on
one:    pin uio0, high
on:     mov h, off
        sync
off:    wire ck=ui2 out=net1
        do 1 { high: d0 }       # psen is high again
        pin uio0, off
        jmp top
miss:   pin net1, low
        mov x, pins
        bclr x, 9, go           # tries until a next ale
        jmp top

# wires 1 to 7 take their bits one after another from net0 once net1 is high, and let go when net1 is low
wires:  mode inv_ck
        mov q, z
        shl y, z, 10
        or pins, y, 17 << 5 | 16        # in net0, ck net1, out uio number z
wire:   do 1 { fall: ; q: dcopy }
        do 1 { high: dz }
        jmp wire
