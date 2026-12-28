# hewlett packard signature listener, clock uio0, data uio1, start uio2, stop uio3
# uio4 and uio5 hold start and stop as these were when clock fell last
# queue 1 gives 16 bits left by all data between a rise of start and a rise of stop
.equ TAPS 0x291

        wire in=uio2 ck=uio0 out=uio4
        spawn keep
        wire in=uio3 ck=uio0 out=uio5
        spawn keep
        wire in=uio1 ck=uio0
arm:    do 1 { fall: ; now: get }
        mov y, io
        mov x, 0
        par z, x, TAPS
        mov q, pins
        bclr q, 4, arm          # a start which is high from a first clock on counts, as with sigrok
        jmp high

one:    do 1 { fall: ; now: get }
        mov y, io
        par z, x, TAPS
        mov q, pins
high:   xor y, z                # for as long as stop is high
        shl y, 15
        shr x, 1
        or x, y
        bset q, 5, one
two:    do 1 { fall: ; now: get }
        mov y, io
        par z, x, TAPS
        mov q, pins
        bset q, 5, over
        xor y, z
        shl y, 15
        shr x, 1
        or x, y
        jmp two
over:   push 1, x
        bclr q, 4, arm
shut:   do 1 { fall: }
        mov x, 0
        par z, x, TAPS
        mov q, pins
        bset q, 4, shut
        jmp arm

keep:   do 1 { fall: ; now: dcopy }
        jmp keep
