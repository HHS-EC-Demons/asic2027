# iso 7816-3 t=0 characters on one open drain wire uio0, for a reader or a card
# queue 0 takes a byte to send, or 0x100 plus how many bytes to hear
# queue 1 gives 0x100 once a byte went through, 0x200 after four refusals, or a byte heard
# a reader drives clk uo0 and rst uo1, a card learns its timing from clk on ui0
.equ CARD 0
.equ ETU 372            # clk cycles per bit
.equ HALF 8             # clocks between edges of clk a reader makes
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        mov x, CARD
        beq x, 1, card
        pin uo1, low
        spawn clk
        mov p, 420*HALF*2       # rst stays low for 400 clk at least
        do 1 { now: }
        do 1 { p: }
        pin uo1, high
        mov p, ETU*HALF*2
        jmp both
card:   wire ck=ui0
        mov x, ETU
        do 1 { rise: }
        mov y, t
edge:   do 1 { rise: }
        dec x, edge
        mov p, t
        sub p, y
both:   shr q, p, 1
        mode lsb od
        wire in=net0 out=uio0
        do 1 { now: dz }

said:   pull x, 0
        bset x, 8, hear
        jmp say
heard:  pull x, 0
        bset x, 8, hear
        wire in=net0 out=uio0
        do 7 { high: }          # 16 bits lie between starts when direction turns
say:    par y, x, 0xff
        shl y, 9
        shl x, 1
        or x, y
        or x, 0x400
        mov z, 4
again:  mov h, refuse
        mov io, x
        do 11 now { p: put }
        do 1 { p: is1 }         # low here asks for this byte again
        do 1 { p: }
        mov y, 0x100
        push 1, y
        jmp said
refuse: do 2 { p: }
        dec z, again
        mov y, 0x200
        push 1, y
        jmp said

hear:   and z, x, 0xff
        wire in=net0 ck=net0 out=uio0
start:  mov h, start
        do 1 { fall: ; q: is0 }
        do 9 { p: get }
        mov x, io
        par y, x, 0x1ff
        bne y, 0, spoilt
        and x, 0xff
        push 1, x
        dec z, start
        jmp heard
spoilt: do 1 { p: d0 }          # ask again from 10.5 to 12 bits after start
        do 1 { p: }
        do 1 { q: dz }
        jmp start

clk:    wire out=uo0
        mov p, HALF
        do 1 { now: d0 }
        do 1 stream { p: d1 ; p: d0 }
        sync                    # never ends
