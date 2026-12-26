# frequency and duty meter on ui0
# any word in queue 0 starts a measurement at next rise
# queue 1 gives clocks high, then clocks low, each as two words, low half first
.equ LAP 32768          # waits longer than this are counted in laps
.equ STEP 30

        wire in=ui0 ck=ui0
loop:   mode
        mov p, STEP
        mov q, LAP-STEP
        pull x, 0
        st zero, [my+0]         # laps while high, then while low
        st zero, [my+1]
        do 1 { rise: }
        mode limit
        mov h, high
        mov y, t
        do 1 { fall: }
fell:   mov h, low
        mov z, t
        do 1 { rise: }
rose:   mov p, t
        sub p, z
        sub y, z, y
        ld x, [my+0]
        jal z, give
        mov y, p
        ld x, [my+1]
        jal z, give
        jmp loop

high:   bclr pins, 8, fell      # it fell just as a lap ran out
        ld x, [my+0]
        add x, 1
        st x, [my+0]
        do 1 { p: is1 ; fall: }
        jmp fell
low:    bset pins, 8, rose
        ld x, [my+1]
        add x, 1
        st x, [my+1]
        do 1 { p: is0 ; rise: }
        jmp rose

# y holds low 16 bits of a time, and x is within 1 of its laps, so top bit of y settles x
give:   push 1, y
        shr q, y, 15
        xor q, x
        bclr q, 0, same
        add x, 1
        bclr y, 14, same
        sub x, 2
same:   shr x, 1
        push 1, x
        jr z
