# DShot from a flight controller, on one of ui0 to ui3 at 150, 300, 600 or 1200 kbit/s, and nobody says which
# queue 1 gets number of its wire, its rate in kbit/s, then 12 bits of each frame with a right check
.equ SAMPLE 27          # 0.54 bits at 1200 kbit/s, where a 0 is low already and a 1 still high
.equ REST 65            # 1.3 bits, a wire stays low for so long only between frames, also before a first one
.equ TAPE0 20 | 20 << 5 | 31 << 10      # wire in=tape0 ck=tape0 as a number

        mark ui0                # tape holds each change of ui0 to ui3, so we may compute longer than a pulse lasts
        rewind 4                # it plays 4 clocks per clock at most, since a shortest pulse has 12
        mode tape inv_ck        # ck is upside down, so high waits for low and fall for a rise
        fork 4                  # one listener for each wire
        shl y, x, 5
        or y, x
        add pins, y, TAPE0
        shl x, 4
        st x, [my]
        mov p, 12
        do 1 { now: ; high: }
        sub x, t, p             # x is when a wire fell
        do 1 { fall: }
        mov y, t                # y is when it rose

pulse:  do 1 { rise: }
        mov q, t                # q is when it fell again
        do 1 { fall: }
        sub z, t, y             # from rise to rise is one bit, or more between frames
        mov p, 0
rate:   blt z, 46, next         # no rate has bits of this length
        blt z, 55, fits
        shr z, 1
        add p, 1
        jmp rate
fits:   bge p, 4, next
        sub x, y, x
        shr x, p
        blt x, REST, next       # low for a short time, so we are inside of a frame
        ld z, [my]
        or z, p                 # wire times 16, plus 0 for 1200, 1 for 600, 2 for 300 or 3 for 150 kbit/s
        fork 2                  # a trial reads this frame, while a listener goes on and never fails
        bne x, 0, trial
next:   mov x, q
        mov y, t
        jmp pulse

trial:  sub x, y, q
        mov p, SAMPLE
        shl p, z                # a shift takes low 4 bits of z
        mov q, p
        add x, p                # below 0 if a first pulse was longer than SAMPLE, so bit 15 is our first bit
        and x, 0x8000
bits:   mode tape inv_ck limit  # a next bit has to come within 1.08 bits
        do 1 { p: get }
        shl io, 14              # second bit waits above 14 more
        do 14 { fall: ; p: get }
        or x, io
        sub y, t, y             # 15 bits and SAMPLE
        shr y, z
        claim y >= 757
        claim y < 800
        shr y, x, 8             # all four nibbles XORed give 0
        xor y, x
        shr p, y, 4
        xor y, p
        and y, 15
        claim y == 0
        bset stat, 4, give      # alone, so our host has a name already
        cut
        mov h, frame
        shr y, z, 4
        push 1, y
        mov y, 1200
        shr y, z
        push 1, y
give:   shr x, 4
        push 1, x

frame:  mode tape inv_ck
        mov p, REST
        shl p, z
        do 1 { now: ; high: }
        mov p, SAMPLE
        shl p, z
        mov q, p
        do 1 { fall: }
        mov y, t
        mode tape inv_ck limit
        do 1 { p: get }
        shl x, io, 15
        do 1 { fall: }
        jmp bits
