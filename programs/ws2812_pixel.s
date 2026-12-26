# one ws2812 led, data in on ui0 and out on uo1
# keeps first 24 bits of a frame, passes on all others
# queue 1 gives green, then red and blue in one word
.equ SAMPLE 36
.equ LATCH 2400         # 40 us low ends a frame

        wire in=ui0 ck=ui0 out=uo1
        mov p, SAMPLE
        mov q, LATCH
        mov h, start
start:  mode
        do 1 { now: d0 }
        do 1 { rise: ; p: get }
        mode limit
        mov x, io
        do 7 { rise: ; p: get }
        mov y, io
        do 16 { rise: ; p: get }
        do 1 stream { rise: d1 ; fall: d0 }
        shl x, 7
        or x, y
        push 1, x
        push 1, io
        sync
