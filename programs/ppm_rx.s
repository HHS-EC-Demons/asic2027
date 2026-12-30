# ppm receiver on ui0, measures from one rise to next
# puts up to 16 channel lengths in us in data words from LENGTHS
# after each gap of GAP us or more, queue 1 gives how many channels came before it
.equ LENGTHS 0
.equ GAP 3000
.equ US 60
.equ MS 1000*US
.equ STEP 30

        wire in=ui0 ck=ui0
        mode limit
        mov h, over
        mov p, STEP
        mov z, 16               # no channel until a first gap
        do 1 { now: }
rise:   mov y, t
        mov x, 0
        mov q, MS
        do 1 { rise: }          # fails a ms after last rise
edge:   mov q, t
        sub q, y
        add q, US/2
        blt q, US, told
us:     add x, 1
        sub q, US
        bge q, US, us
told:   bge x, GAP, gap
        bge z, 16, rise
        st x, [z+LENGTHS]
        add z, 1
        jmp rise
gap:    bge z, 16, none
        push 1, z
none:   mov z, 0
        jmp rise

over:   bset pins, 8, edge      # it rose just as a ms ran out
        mov y, t
        add x, 1000
        mov q, MS-STEP
        do 1 { p: is0 ; rise: }
        jmp edge
