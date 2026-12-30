# DShot to a motor driver on uo0, from a flight controller
# queue 0 takes 12 bits, 11 of throttle and then 1 which asks for telemetry, and our chip adds 4 check bits
.equ BIT 100            # clocks per bit at 600 kbit/s, 50 is DShot1200, 200 DShot300 and 400 DShot150
.equ ZERO BIT*3/8       # clocks high for a 0
.equ ONE BIT*3/4        # clocks high for a 1

        wire ck=net0 out=uo0
        mov p, ONE-ZERO-1       # net0 takes a clock
        do 1 { now: d0 c0 }     # a wire nobody drives is high
        spawn cut
        mov q, ZERO
next:   pull y, 0
        shl y, 4                # room for a check, which is all three nibbles XORed
        shr x, y, 8
        xor x, y
        shr z, x, 4
        xor x, z
        and x, 15
        mov p, 3*BIT            # low for 3 bits between two frames
        do 1 { now: ; p: }
        mov p, BIT-ZERO
        or io, y, x             # comes this late since any do takes a waiting word
        do 16 { p: d1 c1 ; q: put c0 }
        jmp next

# drops our wire at end of a 1, so each bit gets three edges from two threads
cut:    do 1 stream { fall: ; p: d0 }
        sync
