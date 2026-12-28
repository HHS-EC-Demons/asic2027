# rc6 infrared listener on ui0, from a demodulator, low while it sees a carrier
# queue 1 gives mode times 2 plus toggle, then one word of 16 bits, or two in mode 6
.equ T 26667            # 444 us, half a bit
.equ LONG 60000         # 1 ms
.equ LIMIT 37000

        wire in=ui0 ck=ui0
        mov h, idle
idle:   mode inv_in inv_ck      # both are high during a mark
        mov p, LONG
        do 1 { high: ; p: is1 } # 2 ms on can only be a leader
        do 1 { fall: }
        mov p, T*3/2
        mov q, LIMIT
        mode inv_in inv_ck limit
        do 1 { p: ; rise: }     # start bit
        do 1 { fall: }
        do 3 { p: ; edge: get } # skip to middle of each bit, get takes level before it
        mov p, T*2
        mov x, io
        do 1 { p: ; edge: get } # toggle
        mov p, T*5/4
        shl x, 1
        or x, io
        do 1 { p: }
        do 1 { p: ; edge: get } # first bit after it
        mov p, T*3/2
        shl y, io, 15
        do 15 { p: ; edge: get }
        or y, io
        blt x, 12, short
        do 16 { p: ; edge: get }
        push 1, x
        push 1, y
        push 1, io
        jmp idle
short:  push 1, x
        push 1, y
        jmp idle
