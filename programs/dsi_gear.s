# dsi ballast on ui0, low when idle
# keeps its light level in data word 0, and queue 1 gives each new one
.equ TE 50000           # half a bit, 833.3 us

        wire in=ui0 ck=ui0
        mov p, TE*3/4
        mov q, TE
        mov h, hunt
hunt:   mode
        do 1 { now: }
        do 4 { p: is0 }         # no low inside a frame lasts this long
next:   do 1 { rise: }          # middle of start bit
        mode limit
        mov z, 8
bit:    do 2 { p: }             # skip an edge between bits
        do 1 { edge: get }      # middle of a bit, get takes level before it
        shl x, 1
        or x, io
        dec z, bit
        do 1 { p: }
        do 2 { p: is0 }         # stop bits
        and x, 0xff
        st x, [0]
        push 1, x
        mode
        jmp next
