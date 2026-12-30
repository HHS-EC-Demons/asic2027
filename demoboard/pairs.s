# a uart at one of 16 rates, upright or inverted, found by two guesses at a time
# each pair hears one recording from its start, and a right guess tells its number and each byte since then
.equ RATES 0
.word RATES 26 48 52 78 104 125 156 208 312 384 417 625 833 1250 2500 5000      # clocks a bit
.equ SURE 16            # good bytes until a guess counts as right

start:  mark uio4               # tape0 is uio4 from here
        mov y, 0
pair:   mov h, next
        mode lsb tape
        wire in=tape0 ck=tape0
        fork 2
        add y, x                # number of this guess
        and z, y, 15
        ld p, [z+RATES]
        shr p, 1                # half a bit
        shr q, p, 1             # and a quarter
        mov z, 0
        bclr y, 4, byte
        mode lsb tape inv_in inv_ck
byte:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        st io, [my+z]
        add z, 1
        blt z, SURE, byte
        cut                     # a rival with fewer good bytes ends here
        push 1, y
        mov z, 0
old:    ld y, [my+z]
        push 1, y
        add z, 1
        blt z, SURE, old
        mov h, start
more:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        push 1, io
        jmp more

next:   or y, 1                 # both were wrong
        add y, 1
        beq y, 32, start        # and so were all others, so a new recording begins
        rewind 4
        jmp pair
