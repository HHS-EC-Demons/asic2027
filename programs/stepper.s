# stepper motor driver, step on uo0 and direction on uo1
# queue 0 takes a signed number of steps, queue 1 gives 0 when they are done
# speed is steps per tick times 32768, and rises and falls by RAMP each tick
.equ TICK 1200          # 20 us
.equ WIDE 180           # 3 us of step pulse
.equ START 512          # 781 steps per second
.equ TOP 16384          # 25000 steps per second
.equ RAMP 1             # 76000 steps per second, each second
.equ USED 0             # private words, steps spent speeding up
.equ FASTER 1           # 1 while speeding up

        wire out=uo0
        do 1 { now: d0 }
loop:   pull x, 0
        beq x, 0, done
        pin uo1, low
        bclr x, 15, go
        pin uo1, high
        xor x, 0xffff
        add x, 1
go:     mov y, START
        mov z, 0
        st z, [my+USED]
        st z, [my+FASTER]
        do 1 { now: }
        mov p, TICK
        do 1 { p: }             # direction settles before a first step
tick:   mov p, TICK-WIDE
        mov q, WIDE
        add z, y
        shr io, z, 15
        do 1 { p: put ; q: d0 }
        bclr z, 15, speed
        and z, 0x7fff
        dec x, moved
done:   push 1, zero
        jmp loop
moved:  ld p, [my+USED]
        ld q, [my+FASTER]
        add p, q
        st p, [my+USED]
speed:  ld p, [my+USED]         # as many steps are needed to slow down
        sub p, x
        bclr p, 15, slow
        mov q, 0
        sub p, y, TOP
        bclr p, 15, same
        add y, RAMP
        mov q, 1
        jmp same
slow:   mov q, 0
        sub p, y, START+RAMP
        bset p, 15, same
        sub y, RAMP
same:   st q, [my+FASTER]
        jmp tick
