# miller receiver on ui0, as a card hears a reader by iso 14443 a
# queue 1 gives bytes, plus 0x100 if parity is wrong
# then 0x8000 at an end, plus 0x100 times how many bits are left over, plus those bits
.equ HALF 283           # half a bit, 4.72 us
.equ PLAIN 0            # 1 for plain code, where any edge is a mark

        wire ck=ui0
        mov h, end
idle:   mode
        jal p, mark
        mode limit
        mov y, 0                # bit 8 is last bit
        mov z, 0
wait:   mov q, HALF*7/2         # silence ends a frame, sooner after a 0
        bclr y, 8, hear
        mov q, HALF*9/2
hear:   jal p, mark
        bset y, 8, one
        blt x, HALF*5/2, zero   # one bit from a 0 to a 0, half a bit more to a 1
        jmp set
one:    blt x, HALF*5/2, set    # one bit from a 1 to a 1
        jal p, clear            # or a 0 with no mark, and one more bit
        blt x, HALF*7/2, zero
set:    mov p, wait
        shr y, 1
        or y, 0x100
        jmp count
zero:   mov p, wait
clear:  shr y, 1
count:  add z, 1
        bne z, 9, back
        mov z, 0
        par q, y, 0xff
        xor q, 1
        shl q, 8
        xor q, y                # bit 8 stays if parity is wrong
        push 1, q
back:   jr p

end:    mov p, 9
        sub p, z
        bset y, 8, last
        sub z, 1                # a 0 at an end carries no data
last:   shr y, p
        shl z, 8
        or y, z
        or y, 0x8000
        push 1, y
        jmp idle

# clocks since last mark
mark:   jmp look+PLAIN*2
look:   do 1 { fall: }
        jmp seen
        do 1 { edge: }
seen:   ld x, [my+0]
        sub x, t, x
        st t, [my+0]
        jr p
