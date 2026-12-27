# weather sensor of oregon scientific v3, uo0 switches a 433 MHz carrier on and off
# manchester with 1024 bits a second, a 1 is on then off
# queue 0 takes how many digits a message has, then these digits one by one, id first
# a start, a sync and a checksum come from our chip
.equ HALF 29297         # half a bit

        wire out=uo0
        mode lsb
        mov p, HALF
        do 1 { now: d0 }
loop:   pull z, 0
        mov y, 0                # sum of all digits
        mov io, 0xffff
        do 16 now { p: put ; p: putn }
        mov io, 0xaff           # 24 ones in all, then 0 1 0 1
        do 12 { p: put ; p: putn }
digit:  pull x, 0
        add y, x
        mov io, x
        do 4 { p: put ; p: putn }
        dec z, digit
        mov io, y
        do 8 { p: put ; p: putn }
        do 1 { p: d0 }
        do 16 { p: }            # 8 bits of silence at least
        jmp loop
