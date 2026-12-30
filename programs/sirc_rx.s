# sony sirc infrared receiver on ui0, from a demodulator, low while it sees a carrier
# queue 1 gives a bit count, 12, 15 or 20, then bits low first, in two words if above 16
.equ MID 54000          # 900 us, a mark lasts 600 for a 0 and 1200 for a 1
.equ LIMIT 65000        # 1083 us without a mark ends a frame
.equ SOON 141600        # 2.36 ms, a first sample comes 2.1 ms after a leader's test, or 2.66 ms with rc6

        wire in=ui0 ck=ui0
        mov p, MID
        mov q, LIMIT
idle:   mov h, idle
        mode inv_in inv_ck      # both are high during a mark
        do 1 { high: }
mark:   mov x, t
        do 1 { high: }          # 1.8 ms on can only be a leader
        sub x, t, x
        sub x, p
        bne x, 0, mark          # it went dark in between, so this is a first half again
        add x, t, SOON%65536
        do 1 { fall: }
        mode inv_in inv_ck limit
        mov h, end
        mov z, 0
        do 1 { rise: ; p: get }
        sub x, t, x
        shl y, io, 15
        bclr x, 15, idle
        jmp first
bit:    do 1 { rise: ; p: get }
        shl y, io, 15
first:  shr x, 1
        or x, y
        add z, 1
        bne z, 16, bit
        st x, [my+0]
        jmp bit
end:    beq z, 12, good
        beq z, 15, good
        bne z, 20, idle
good:   mov y, 16
        sub y, z
        shr x, y                # shift counts wrap at 16
        push 1, z
        blt z, 17, one
        ld y, [my+0]
        push 1, y
one:    push 1, x
        jmp idle
