# rc5 infrared receiver on ui0, from a demodulator that is low while it sees a carrier
# queue 1 gives 13 bits, 1 (0 for commands from 64), toggle, 5 of address, 6 of command
.equ STEP 40000         # 667 us, twice this is three quarters of a bit
.equ LIMIT 40000
.equ LOOK 24000         # 400 us, less than any mark

        wire in=ui0 ck=ui0
        mov h, idle
idle:   mode
        mov p, LOOK
        do 1 { now: }
        do 7 { p: is1 }         # 2.4 ms of dark cannot be inside a frame
        do 1 { fall: }          # middle of start bit
        mov p, STEP
        mov q, LIMIT
        mode limit
        mov z, 13
bit:    do 2 { p: }             # skip an edge between bits
        do 1 { edge: get }      # middle of a bit, get takes level before it
        shl x, 1
        or x, io
        dec z, bit
        and x, 0x1fff
        push 1, x
        jmp idle
