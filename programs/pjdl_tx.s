# pjdl sender in mode 1 on uio0, one wire with a pull down, for pjon packets
# queue 0 takes bytes of a frame, plus 0x100 on a last one, or plus 0x300 if it wants an answer
# queue 1 gives each answer, 6 from a receiver which took a frame, or 0x100 for none
.equ US 60
.equ BIT 44*US          # 40, 28 or 26 us in modes 2 to 4
.equ PAD 110*US         # 92, 70 or 65 us
.equ LATENCY 13*US      # 10, 8 or 5 us
.equ IDLE PAD+9*BIT+BIT/2+LATENCY

        wire in=uio0 ck=uio0 out=uio0
take:   pull x, 0
        mode inv_ck
        mov y, now
        and y, 0xfff            # up to 68 us more, so two senders seldom start at once
        add p, y, IDLE
        do 1 { now: }
        do 1 { high: }          # wire was low for so long
        mode lsb
        mov p, BIT
        mov q, PAD
        mov y, 2
        do 3 now { p: d1 ; q: d0 }      # three sync pads
byte:   do 1 { p: d1 ; q: d0 }
        mov io, x
        do 8 { p: put }
        add y, 1
        bset x, 8, done
        pull x, 0
        jmp byte
done:   do 1 { p: d0 }
        do 1 { now: dz }
        bclr x, 9, take

        mode lsb limit
        mov h, none
        mov p, BIT/4
busy:   do 1 { p: get }
        mov x, io
        bne x, 0, heard
        dec y, more             # about 20 us for each byte of a frame
        jmp none
more:   do 1 { now: d1 ; p: dz }
        jmp busy
heard:  mov q, PAD+20*US
        mov p, BIT/2
        do 1 { fall: ; p: is0 } # an answer has one more sync pad in front
        do 1 { rise: }
        guard uio0 low
        mov p, PAD-12*US
        do 1 { p: }
        guard off
        do 1 { fall: }
        mov p, BIT/2
        do 1 { p: is0 }
        mov p, BIT
        do 8 { p: get }
        mov x, io
        push 1, x
        jmp take
none:   guard off
        mov x, 0x100
        push 1, x
        jmp take
