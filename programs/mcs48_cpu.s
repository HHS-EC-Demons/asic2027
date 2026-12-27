# 8048 end of a program memory bus, d0 to d7 uio0 to uio7, ale uo0, psen uo1, a8 to a11 uo2 to uo5
# queue 0 takes an address and a count of bytes to fetch, queue 1 gives these bytes
# keeps times of a cpu at 6 mhz, where one fetch takes 2.5 us
.equ LONG 30            # ale is high, and later data comes after psen falls
.equ SHORT 12           # address stays, bus is free, and rest of psen

        mode lsb
        pin net1, low
        pin uo0, low
        pin uo1, high
        mov p, 1
        mov z, 7
more:   spawn wires
        dec z, more
        mov p, LONG
        mov q, SHORT
next:   pull y, 0
        pull z, 0
page:   pin uo2, low
        bclr y, 8, a9
        pin uo2, high
a9:     pin uo3, low
        bclr y, 9, a10
        pin uo3, high
a10:    pin uo4, low
        bclr y, 10, a11
        pin uo4, high
a11:    pin uo5, low
        bclr y, 11, fetch
        pin uo5, high

fetch:  wire ck=net1 out=net0
        mov io, y
        do 8 { now: put c1 }
        pin uio0, low
        bclr y, 0, even
        pin uio0, high
even:   wire ck=uo0
        do 1 now { p: c1 ; p: c0 }
        wire ck=uo1 out=net1
        do 1 stream { q: put ; q: c0 }  # a 0 frees all wires, then psen falls
        pin uio0, off
        do 1 { p: }
        and x, pins, 0xff
        do 1 { q: c1 }
        push 1, x
        add y, 1
        dec z, again
        jmp next
again:  and x, y, 0xff
        bne x, 0, fetch
        jmp page

# wires 1 to 7 take their bits one after another from net0 once net1 is high, and let go when net1 is low
wires:  mode inv_ck
        mov q, z
        shl y, z, 10
        or pins, y, 17 << 5 | 16        # in net0, ck net1, out uio number z
wire:   do 1 { fall: ; q: dcopy }
        do 1 { high: dz }
        jmp wire
