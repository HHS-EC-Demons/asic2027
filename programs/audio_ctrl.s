# i2s and tdm clock controller that sends and receives, sck uio0, ws uio1, data out uio2, data in uio3
# ws is low for first half of a frame, and data starts one sck after ws moves
# 16 bit words leave from a ring of 64 at OUT and arrive in a ring of 64 at IN
# POS shows where next word will arrive
.equ BITS 64            # sck per frame, 32, 64 or 128
.equ CLKS 1250          # clocks per frame, 1250 for 48 kHz
.equ HIGH CLKS/BITS/2
.equ OUT 256
.equ IN 320
.equ POS 0
.word POS 0

        mov z, 0
        wire ck=net0 out=uio1
        spawn frame
        wire ck=net0 out=uio2
        spawn send
        wire in=uio3 ck=uio0
        spawn recv
        wire ck=uio0 out=net0           # net0 is sck two clocks early
        mov p, 100
        mov q, CLKS/BITS-HIGH
        mov x, 0
        do 1 { now: d1 c1 }
        do 1 { p: d0 c0 ; p: d1 c1 }    # one long sck, so other threads are ready
        do 4 stream { p: d0 c0 ; q: d1 c1 get }
        mov p, HIGH
tick:   add x, CLKS%BITS                # some sck last one clock longer, so a frame is exact
        mov y, HIGH
        blt x, BITS, turn
        sub x, BITS
        mov y, HIGH+1
turn:   mov z, io                       # once every 4 sck
        mov z, y                        # one step later is far from any use of p
        mov p, y
        jmp tick

frame:  mov x, 0
        mov y, BITS/32
        mov io, x
        do 16 stream { fall: put }
        jmp half
same:   mov io, x
half:   dec y, same
        xor x, 0xffff
        mov y, BITS/32
        jmp same

send:   do 1 { fall: }
        ld io, [z+OUT]
        do 16 stream { fall: put }
next:   add z, 1
        and z, 63
        ld io, [z+OUT]
        jmp next

recv:   do 1 { rise: }
        do 16 stream { rise: get }
word:   mov x, io
        st x, [z+IN]
        add z, 1
        and z, 63
        st z, [POS]
        jmp word
