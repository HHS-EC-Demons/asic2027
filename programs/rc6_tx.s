# rc6 infrared sender on uo0, 1 is on then off, 0 is off then on
# queue 0 takes mode times 2 plus toggle, then address and command in one word
.equ T 26667            # 444 us, half a bit
.equ ON 556             # carrier of 36 kHz, a third of it lit
.equ OFF 1111
.equ REST 188           # halves of silence, at least 6, so frames start 107 ms apart

        pin net0, low
        spawn light
        wire out=net0
        mov p, T
        mov q, T*2
loop:   pull x, 0
        pull y, 0
        do 1 { now: d1 }
        do 5 { p: }
        do 1 { p: d0 }          # 6 units on, 2 off
        do 1 { p: }
        shr z, x, 1
        or io, z, 8             # start bit, then mode
        do 4 { p: put ; p: putn }
        mov io, x
        do 1 { p: put ; q: putn } # toggle is twice as long
        do 1 { p: }
        mov io, y
        do 16 { p: put ; p: putn }
        do 1 { p: d0 }
        mov z, REST
quiet:  do 1 { p: }
        dec z, quiet
        jmp loop

# carrier while net0 is high
light:  wire ck=net0 out=uo0
        mov p, ON
        mov q, OFF
        mov h, dark
dark:   guard off
        do 1 { now: d0 }
        do 1 { rise: d1 }
        guard net0 low
        do 1 stream { p: d0 ; q: d1 }
        sync
