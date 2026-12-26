# dali controller, bus drive uo0, bus level ui0, both high when idle
# queue 0 takes 16 bit forward frames, address in its high byte
# queue 1 gives an answer byte, 0x100 when nobody answers, or 0x200 when answers collide
.equ TE 25000           # half a bit, 416.7 us

        wire in=ui0 ck=ui0 out=uo0
        mov p, TE
        do 1 { now: d1 }
loop:   pull x, 0
        mode                    # high bit first
        mov q, TE
        do 1 now { p: d0 ; p: d1 }      # start bit, a one is low then high
        mov io, x
        do 16 { p: putn ; p: put }
        do 5 { p: d1 }          # two stop bits
        mode inv_in limit
        mov q, TE*3/2
        mov h, first
        guard ui0 low
        do 16 { p: }            # an answer starts within 26 half bits
        do 10 { p: }
        guard off
        mov x, 0x100
        jmp done
first:  guard off
        mov h, mixed
        do 1 { edge: }          # middle of its start bit
        do 8 { q: ; edge: get } # level just before each middle is inverse of a bit
        do 1 { q: }
        do 3 { p: is0 }         # inverted, so a quiet bus
        mov x, io
        jmp done
mixed:  idle
        mov x, 0x200
done:   push 1, x
        do 16 { p: }            # 22 half bits before next forward frame, even after a slow answer
        do 8 { p: }
        jmp loop
