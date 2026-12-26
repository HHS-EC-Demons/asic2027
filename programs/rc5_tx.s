# rc5 infrared sender on uo0, 0 is on then off, 1 is off then on
# queue 0 takes 13 bits, 1 (0 for commands from 64), toggle, 5 of address, 6 of command
.equ HALF 53333         # 889 us
.equ ON 556             # carrier of 36 kHz, a third of it lit
.equ OFF 1111
.equ REST 99            # halves of silence, so frames start 64 bits apart

        pin net0, low
        spawn light
        wire out=net0
        mov p, HALF
loop:   pull x, 0
        do 1 { now: }
        or io, x, 0x2000        # start bit
        do 14 { p: putn ; p: put }
        do 1 { p: d0 }
        mov y, REST
quiet:  do 1 { p: }
        dec y, quiet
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
