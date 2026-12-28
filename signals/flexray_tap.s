# flexray listener at 10 mbit/s on ui0, drives nothing
# queue 2 gives bytes of a frame, first bit lowest, 0x100 more if another one follows, or 0x200 if coding is broken

        spawn falls
        spawn deep
        jmp hear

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
