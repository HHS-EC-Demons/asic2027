# ws2812 receiver on ui0
# queue 1 gives each byte, then 0x8000 plus a byte count once wire stays low
.equ SAMPLE 36          # 0.6 us after a rise, between a 0 and a 1
.equ LATCH 2400         # 40 us

        wire in=ui0 ck=ui0
        mov p, SAMPLE
        mov q, LATCH
        mov h, end
start:  mov z, 0
        mode
        do 1 { rise: ; p: get } # first bit may come at any time
        mode limit
        mov x, io
        do 7 { rise: ; p: get }
        do 8 stream { rise: ; p: get }
        shl x, 7
        or x, io
        push 1, x
more:   add z, 1
        mov x, io
        push 1, x
        jmp more
end:    or z, 0x8000
        push 1, z
        jmp start
