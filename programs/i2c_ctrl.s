# i2c controller, scl uio2, sda uio3
# queue 0 word is a byte, plus 0x100 start first, 0x200 stop after, 0x400 read, 0x800 read then nack
# queue 1 gives 0 for ack, 1 for nack, or a byte read
.equ HIGH 50            # clocks scl stays high, 245 for 100 kHz
.equ DELAY 50           # clocks from scl falling to a change of sda, 110 for that

        wire in=uio3 ck=uio2 out=uio3
        mode od
        mov p, HIGH
        mov q, DELAY
        mov h, lost
        do 1 { now: dz cz }
loop:   pull x, 0
        do 1 { now: }
        bclr x, 8, body
        do 1 { q: dz ; p: cz }  # start, sda falls while scl is high
        do 1 { high: ; high: d0 }
        do 1 { p: c0 }
body:   bset x, 10, read
        rev y, x, 8
        mov z, 8
wbit:   mov io, y
        do 1 { q: put ; p: cz }
        do 1 { high: isout c0 } # another controller pulling sda low refutes this
        shr y, 1
        dec z, wbit
        do 1 { q: dz ; p: cz }
        do 1 { high: get c0 }
        push 1, io
        jmp tail
read:   do 1 { q: dz }
        mov q, DELAY+HIGH
        do 8 { q: cz ; high: get c0 }
        mov q, DELAY
        push 1, io
        bset x, 11, nack
        do 1 { q: d0 ; p: cz }
        jmp ackd
nack:   do 1 { q: dz ; p: cz }
ackd:   do 1 { high: c0 }
tail:   bclr x, 9, loop
        do 1 { q: d0 ; p: cz }  # stop, sda rises while scl is high
        do 1 { high: dz ; p: }
        jmp loop
lost:   do 1 { now: dz cz }
        mov y, 0xffff
        push 1, y
        jmp loop
