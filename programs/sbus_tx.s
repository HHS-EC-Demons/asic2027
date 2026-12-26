# sbus sender on uo0, inverted 100 kbaud 8e2, a 25 byte frame every 14 ticks
# data words 0 to 15 hold 16 channels, word 16 flags
.equ BIT 600
.equ TICK 30000         # 0.5 ms

        wire out=uo0
        mode lsb inv_out
        do 1 { now: d1 }
        spawn beat
        spawn cut11
        spawn frame
        mov p, BIT-1
send:   pull x, 2
        par y, x, 0xff
        shl y, 9
        shl x, 1
        or x, y
        or x, 0xc00             # two stop bits
        mov io, x
        do 12 { now: put ; p: }
        jmp send

beat:   mov p, TICK
        do 1 { now: }
        push 3, zero
more:   do 14 { p: }
        push 3, zero
        jmp more

frame:  wire in=net1 ck=net2    # takes channel bits 8 at a time
        mode lsb
        mov p, 20
        do 1 { now: c0 }
start:  pull x, 3
        mov x, 0x0f
        push 2, x
        mov y, 22
eight:  do 8 now { p: c1 ; p: c0 get }
        push 2, io
        dec y, eight
        ld x, [16]
        push 2, x
        push 2, zero
        jmp start

cut11:  wire ck=net2 out=net1   # gives them out of words of 11
        mode lsb
        mov z, 0
next:   ld io, [z]
        do 11 { rise: put }
        add z, 1
        and z, 15
        jmp next
