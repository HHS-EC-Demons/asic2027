# nec infrared receiver on ui0, from a demodulator, low while it sees a carrier
# queue 1 gives a command, then its address, or only 0x100 for a repeat code
# an address with a matching inverse comes as 8 bits, others as 16
.equ LONG 60000         # 1 ms
.equ MID 50600          # 843 us after a mark, next mark is on for a 0 and not yet for a 1
.equ LIMIT 65000        # 1083 us
.equ PAST 30000         # 500 us, from a last sample of a leader into its silence

        wire in=ui0 ck=ui0
        mov h, idle
idle:   mode inv_ck             # ck is high during a mark
        mov p, LONG
        do 1 { high: }
        do 4 { p: is0 }         # 5 ms on can only be a leader
        do 1 { fall: }
        mov p, MID
        do 4 { p: get }         # a repeat code has its mark at third sample
        mov x, io
        beq x, 0b1101, again
        bne x, 0b1111, idle
        mov p, PAST
        do 1 { p: }
        mov p, MID
        mov q, LIMIT
        mode inv_ck limit       # a frame cut short ends at LIMIT
        do 1 { rise: }
        mov z, 32
bit:    do 1 { fall: ; p: get }
        shr x, 1
        shl y, io, 15
        or x, y
        bclr y, 15, same
        do 1 { rise: }
same:   dec z, more
        shr y, x, 8
        xor y, x
        and y, 0xff
        bne y, 0xff, idle       # command and inverse differ
        and x, 0xff
        push 1, x
        ld x, [my+0]
        shr y, x, 8
        xor y, x
        and y, 0xff
        bne y, 0xff, wide
        and x, 0xff
wide:   push 1, x
        jmp idle
more:   bne z, 16, bit
        st x, [my+0]
        jmp bit
again:  mov x, 0x100
        push 1, x
        jmp idle
