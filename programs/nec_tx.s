# nec infrared sender on uo0
# queue 0 takes a command byte, then an address
# an address below 0x100 goes out with its inverse, others as 16 bits
# 0x100 instead of a command sends a repeat code, and takes no address
.equ UNIT 33750         # 562.5 us
.equ ON 526             # carrier of 38 kHz, a third of it lit
.equ OFF 1053

        pin net0, low
        spawn light
        wire out=net0
        mov p, UNIT
loop:   pull x, 0
        bset x, 8, head
        xor y, x, 0xff
        shl y, 8
        or y, x                 # command, then its inverse
        pull z, 0
        bge z, 0x100, head
        xor q, z, 0xff
        shl q, 8
        or z, q
head:   do 1 { now: d1 }
        do 15 { p: }
        do 1 { p: d0 }          # 9 ms on
        bset x, 8, again
        do 7 { p: }
        do 1 { p: d1 }          # 4.5 ms off
        mov x, 32
bit:    do 1 { p: d0 }          # 1 unit on, then 1 off for a 0 and 3 for a 1
        bclr z, 0, short
        do 2 { p: }
short:  do 1 { p: d1 }
        shr z, 1
        dec x, more
last:   do 1 { p: d0 }
        do 1 { p: }
        jmp loop
more:   bne x, 16, bit
        mov z, y
        jmp bit
again:  do 3 { p: }
        do 1 { p: d1 }          # 2.25 ms off
        jmp last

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
