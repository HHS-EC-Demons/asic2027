# bidirectional DShot on uio0 from a flight controller, on a wire with a pull up
# queue 0 takes 12 bits, 11 of throttle and then 1 which asks for telemetry
# queue 1 gives a period of 12 bits which a motor driver answers each frame with,
# or 0x8000 if its check is wrong, or 0xffff if it is silent
.equ BIT 100            # clocks per bit at 600 kbit/s, 200 is DShot300
.equ ZERO BIT*3/8       # clocks low for a 0, since all levels are upside down
.equ ONE BIT*3/4        # clocks low for a 1
.equ HALF BIT*2/5       # half a bit of an answer, which comes at 5/4 of our rate
.equ REST 2400          # 40 us of silence before a frame
.equ GIVEUP 6000        # 100 us without an answer

# 5 bits for each 4, where a 1 is a change of level and nrzi reads a change as 0, so codes are inverted here
.equ CODES 0
.word CODES 16 12 4 16 1 8 0 16 7 6 5 16 3 2 16 16 15 14 13 16 11 10 9 16 16 16 16 16 16 16 16 16

        wire ck=net0 out=uio0
        mov p, ONE-ZERO-1       # net0 takes a clock
        do 1 { now: c0 }
        spawn cut
next:   mode
        pull y, 0
        shl y, 4                # room for a check, which is all three nibbles XORed, then inverted
        shr x, y, 8
        xor x, y
        shr z, x, 4
        xor x, z
        and x, 15
        xor y, 15
        wire in=uio0 ck=uio0 out=uio0
        mov p, REST
        mov q, ZERO
        do 1 { high: d1 }
        wire ck=net0 out=uio0
        mov p, BIT-ZERO
        xor io, y, x
        do 16 { p: d0 c1 ; q: putn c0 }
        do 1 { p: dz }          # let go once our last bit is over
        wire in=uio0 ck=uio0
        mov p, HALF
        mov q, GIVEUP
        mov h, silent
        mode limit sync nrzi    # each edge of an answer puts our next sample into middle of a bit
        do 1 { fall: ; p: get } # it begins with a 0
        mov x, io
        mov q, HALF
        do 10 { p: ; q: get }
        mov x, io
        do 10 { p: ; q: get }
        mov y, io
        mov h, wrong
        shr z, x, 5
        jal p, nibble
        and z, x, 31
        jal p, nibble
        shr z, y, 5
        jal p, nibble
        and z, y, 31
        jal p, nibble
        shr x, q, 8             # all four nibbles XORed give 15
        xor x, q
        shr y, x, 4
        xor x, y
        and x, 15
        claim x == 15
        shr x, q, 4
tell:   push 1, x
        jmp next
wrong:  mov x, 0x8000
        jmp tell
silent: mov x, 0xffff
        jmp tell

nibble: ld z, [z+CODES]
        claim z < 16            # 16 marks a code which does not exist
        shl q, 4
        or q, z
        jr p

# raises our wire at end of a 1, so each bit gets three edges from two threads
cut:    do 1 stream { fall: ; p: d1 }
        sync
