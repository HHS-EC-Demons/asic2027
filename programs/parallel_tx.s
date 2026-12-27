# sender for an 8 bit parallel bus, data uio0 to uio7, select uo1, others read at a rising clk on uo0
# words 0 to 127 hold up to 256 bytes, 8 words for 16 bytes, word n for wire n with first byte in its high bit
# queue 0 takes a count of 16 byte blocks to send, and queue 1 gives a 1 after them
.equ HALF 2             # 15 MHz
.equ LEAD 60            # clocks for 8 threads to fetch their first words
.equ COUNT 160          # queue 2 stays empty, so its room is free

        pin uo1, high
        wire ck=uo0 out=net0
        do 1 { now: d0 c1 }
        mov z, 7
more:   spawn wires
        dec z, more
next:   pull x, 0
        st x, [COUNT]
        pin uo1, low
        do 1 { now: d1 }        # starts all wires
        wire ck=uo0 out=uio0
        mov p, LEAD+1
        mov z, 0
        ld io, [z]
        do 16 stream { p: put c0 ; p: c1 }
        mov p, HALF
        jmp left
feed:   add z, 8
        ld io, [z]
left:   dec x, feed
        sync
        wire ck=uo0 out=net0
        do 1 { now: d0 }
        pin uo1, high
        mov x, 1
        push 1, x
        jmp next

# wires 1 to 7
wires:  shl y, z, 10
        or pins, y, 31 | 16 << 5        # no in, ck net0, out uio number z
wire:   mov p, LEAD
        do 1 { rise: }
        ld x, [COUNT]
        ld io, [z]
        do 16 stream { p: put ; p: }
        mov p, HALF
        jmp rest
fetch:  add z, 8
        ld io, [z]
rest:   dec x, fetch
        sync
        and z, 7
        jmp wire
