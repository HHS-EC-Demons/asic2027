# dali listener on uio0, high when idle, drives nothing
# queue 1 gives one or two bytes of a frame, then 0x100
.equ TE 25000           # half a bit, 416.7 us

        wire in=uio0 ck=uio0
        mov p, TE*3/2
idle:   mode inv_in             # a level just before a middle is inverse of a bit
        mov h, idle
        do 1 { fall: }
        mode inv_in limit
        mov q, TE*3/2
        do 1 { edge: }          # middle of a start bit
        mov q, TE
        mov h, over
byte:   do 8 { p: ; edge: get }
        push 1, io
        jmp byte
over:   mov x, 0x100
        push 1, x
        jmp idle
