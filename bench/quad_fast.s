# quad spi controller for fast flash chips, cs uio0, sck uio3, data uio1 uio2 uio4 uio5, takes five threads
# takes and gives same words as programs/quad_ctrl.s, but an even number to send on four lines and at most 48
# before cs falls each line thread picks its own bits of words to send, so on pads a line only shows one bit a clock,
# and after cs rises lines put bits they read together again
.equ HALF 1             # clocks between changes of sck
.equ T 4                # clocks per bit on net1
.equ LEAD 110           # clocks from a start pulse to first bit
.equ WAY 0              # bit 0 lines read, bit 1 at pads, and above bit 7 how much later than LEAD
.equ COUNT 1            # words for each line
.equ PLANES 4           # 12 words for each line
.equ WORDS 52
.equ NET 17|31<<5|17<<10

        pin uio0, high
        mov z, PLANES
        mov y, 0
        mov q, 5|31<<5|5<<10    # first of four bits is high one
        spawn line
        add z, 12
        add y, T
        mov q, 4|31<<5|4<<10
        spawn line
        add z, 12
        add y, T
        mov q, 2|31<<5|2<<10
        spawn line
        add z, 12
        add y, T
        mov q, 1|31<<5|1<<10
        spawn line
        wire ck=uio3 out=net0
        do 1 { now: d0 c0 }

main:   pull x, 0
        pull y, 0
        and q, y, 255
        beq q, 0, cmd
        mov z, WORDS
fill:   pull p, 0
        st p, [z]
        add z, 1
        dec q, fill
        bset x, 8, cmd          # one line sends these
        and p, y, 255
        mov z, 1|3<<8
        jal q, go
        wire out=net1
        mov p, LEAD+1
        mov z, WORDS
        ld io, [z]
        do 16 stream { p: put }
        mov p, T
        and q, y, 255
        jmp fed
feed:   add z, 1
        ld io, [z]
fed:    dec q, feed
        sync
        jal q, rest

cmd:    wire ck=uio3 out=uio1
        mov p, HALF
        pin uio0, low
        mov io, x
        do 8 now { p: put c0 ; p: c1 }
        bset x, 8, one
        and p, y, 255
        beq p, 0, back
        mov z, 2
        jal q, go
        and x, y, 255
        shr x, 1                # 8 clocks for two words
        jal q, clocks
back:   shr p, y, 8
        beq p, 0, end
        mov z, 3|(10*HALF+2)<<8
        jal q, go
        shr x, y, 8
        add x, 2                # 4 clocks of rest come first
        shr x, 1
        jal q, clocks
        do 1 { now: c0 }
        pin uio0, high
        shr p, y, 8
        mov z, 0
        jal q, go
        wire in=net1
        mov p, LEAD+4
        do 16 stream { p: get }
        mov p, T
        mov z, WORDS
        shr x, y, 8
join:   st io, [z]
        add z, 1
        dec x, join
        idle
        jal q, rest
        mov z, WORDS
        shr x, y, 8
tell:   ld q, [z]
        push 1, q
        add z, 1
        dec x, tell
        jmp main
end:    do 1 { now: c0 }
        pin uio0, high
        jmp main

one:    ld io, [WORDS]
        do 16 now { p: put c0 ; p: c1 }
        ld io, [WORDS+1]
        do 8 now { p: put c0 ; p: c1 }
        do 4 now { p: dz c0 ; p: c1 }
        jmp back

# starts all lines, p is how many words, z is their way
go:     st z, [WAY]
        add p, 3
        shr p, 2
        st p, [COUNT]
        wire ck=uio3 out=net0
        do 1 { now: d1 c0 }
        pin net0, low
        jr q

# 8 clocks x times, then lines get time to end
clocks: wire ck=uio3
        mov p, LEAD+1
        do 8 stream { p: c0 put ; p: c1 }
        mov p, HALF
        jmp left
more:   mov io, 0
left:   dec x, more
        sync
rest:   mov p, 64*T+100
        do 1 { p: }
        jr q

line:   st z, [my]
        st q, [my+1]
        st y, [my+2]
next:   wire ck=net0
        do 1 { rise: }
        ld z, [my]
        ld x, [WAY]
        ld y, [COUNT]
        bset x, 1, pads
        mov pins, NET
        ld p, [my+2]
        mov q, 4*T
        jmp both
pads:   ld pins, [my+1]
        mov p, 0
        mov q, 2*HALF
both:   add p, LEAD
        bset x, 0, take
        ld io, [z]
        do 16 stream { p: put }
        mov p, q
        jmp given
give:   add z, 1
        ld io, [z]
given:  dec y, give
        do 1 { q: dz }
        jmp next
take:   shr x, 8
        add p, x
        do 16 stream { p: get }
        mov p, q
got:    st io, [z]
        add z, 1
        dec y, got
        idle
        jmp next
