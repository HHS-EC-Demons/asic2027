# nes or snes controller, latch uio0, clock uio1, data uio2
# buttons are data word 0, first one in bit 15, 1 is pressed, nes uses high 8 bits and leaves others at 1
.word 0 0

        mode inv_out
        wire ck=uio0 out=uio2
        do 1 { rise: }
load:   guard off
        wire ck=uio1 out=uio2
        do 1 { now: }                   # drops a word left from last read
        ld io, [0]
        do 16 stream now { rise: put }
low:    mov x, pins
        bset x, 0, low                  # until latch falls
        guard uio0 high
        mov h, load
fill:   mov io, 0xffff                  # data stays low after last button
        jmp fill
