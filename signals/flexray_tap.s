# flexray listener at 10 mbit/s on ui0, drives nothing
# queue 1 gives bytes of a frame, first bit lowest, 0x100 more if another one follows, or 0x200 if coding is broken
.equ HEAD 0             # place of next byte in memory
.equ RING 256           # a frame is faster than a host, so this memory holds 256 bytes

        mov z, RING
        st z, [HEAD]
        spawn falls
        spawn hear
        spawn keep
give:   ld y, [HEAD]
        sub y, z
        beq y, 0, give
        ld x, [z]
        push 1, x
        add z, 1
        or z, RING
        and z, 511
        jmp give

keep:   mov z, RING
one:    pull x, 2
        st x, [z]
        add z, 1
        or z, RING
        and z, 511
        st z, [HEAD]
        jmp one

# net1 flips at each fall in a frame, since rises may come 40 ns off
falls:  wire ck=ui0 out=net1
        do 1 { now: d0 }
        mov h, rest
        mov q, 96               # 16 bits without a fall end a frame
rest:   mode
        mov p, 30
        do 1 { high: }
        do 1 { fall: dflip }    # start sequence
        mode limit
        do 1 { rise: }
        do 1 { fall: dflip }    # low bit before first byte
        do 16 stream { fall: dflip }
        sync

hear:   wire in=ui0 ck=ui0
        mode lsb
        mov p, 66
        do 1 { high: }          # 11 bits of rest
        wire in=ui0 ck=net1
        mode sync lsb
        mov p, 600
        mov q, 2
        do 1 { edge: }
        do 10 stream { p: get } # each fall moves next sample to 3 clocks behind it
        mov p, 6
        mov x, io               # a low bit, a byte and a high bit
        bset x, 0, quit         # no fall came
more:   shr x, 1
        push 2, x
        bclr x, 8, quit
        mov x, io
        bclr x, 0, more
        mov x, 0x200
        push 2, x
quit:   idle
        jmp hear
