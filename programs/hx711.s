# reads an HX711, an amplifier for weighing scales which gives 24 bits
# clock uo0, data ui0, queue 1 gives high 16 bits of each reading, then low 8 bits
.equ HALF 60                    # 1 us, since a clock which stays high for 60 us turns this part off

        wire in=ui0 ck=uo0
        mov p, HALF
        do 1 { now: c0 }
ready:  sync                    # until our last pulse is over
        bset pins, 8, ready     # data falls once a reading is ready
        do 16 now { p: c1 ; p: c0 get } # time counts from here, not from our last pulse
        push 1, io
        do 8 { p: c1 ; p: c0 get }
        push 1, io
        do 1 { p: c1 ; p: c0 }  # pulse 25 asks for a gain of 128 next time
        jmp ready
