# microwire controller for a 93c46 in 16 bit form, cs uio0, di uio1, do uio2, sk uio3
# queue 0 takes a start bit, 2 of opcode and 6 of address as 9 bits, plus 0x200 when a data word follows,
# 0x400 to read a word into queue 1, or 0x800 to wait for a write, which puts 1 in queue 1
.equ HALF 30

        wire in=uio2 ck=uio3 out=uio1
        mov p, HALF
        pin uio0, low
        do 1 { now: d0 c0 }
next:   pull x, 0
        pin uio0, high
        do 1 { now: }
        mov io, x
        do 9 { p: put c0 ; p: c1 }
        bset x, 10, read
        bclr x, 9, done
        pull y, 0
        do 1 { now: }
        mov io, y
        do 16 { p: put c0 ; p: c1 }
done:   do 1 { p: d0 c0 }
low:    do 1 { p: }
        pin uio0, low
        do 1 { now: ; p: }
        bclr x, 11, next
        pin uio0, high
        do 1 { now: ; p: }
        do 1 { p: }                     # do shows busy or ready by now
poll:   mov y, pins
        bclr y, 2, poll
        pin uio0, low
        mov y, 1
        push 1, y
        do 1 { now: ; p: }
        jmp next
read:   do 1 { p: d0 c0 }
        do 1 { p: c1 ; p: c0 }          # do moves as sk rises, so read it at next one
        do 16 { p: get c1 ; p: c0 }
        push 1, io
        jmp low
