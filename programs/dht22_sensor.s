# dht22 sensor on uio0
# host keeps humidity in data word 0 and temperature in word 1, both in tenths
.equ START 46000        # 767 us low asks for a reading
.equ WAIT 1800          # 30 us from release to answer
.equ ANSWER 4800        # 80 us low, then 80 high
.equ LOW 3000           # 50 us before each bit
.equ ZERO 1620          # 27 us high
.equ ONE 4200           # 70 us high
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od inv_ck          # ck is high while wire is low
loop:   mov p, START
        do 1 { high: ; fall: }
        mov p, WAIT
        ld x, [0]
        ld y, [1]
        do 1 { p: d0 }
        st x, [my+0]
        st y, [my+1]
        shr z, x, 8
        add z, x
        add z, y
        shr y, 8
        add z, y
        shl z, 8
        st z, [my+2]
        mov p, ANSWER
        do 1 { p: dz }
        mov p, LOW
        mov q, ANSWER           # q holds length of each high
        mov z, 0
word:   ld x, [my+z]
        mov y, 16
        bne z, 2, bit
        mov y, 8
bit:    do 1 { q: d0 ; p: dz }
        mov q, ZERO
        bclr x, 15, next
        mov q, ONE
next:   shl x, 1
        dec y, bit
        add z, 1
        bne z, 3, word
        do 1 { q: d0 ; p: dz }
        jmp loop
