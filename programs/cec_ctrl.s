# hdmi cec initiator on uio0
# queue 0 takes bytes of a frame, header first, plus 0x100 on its last one
# queue 1 gives 0 after each byte with an ack, 1 without, or once 2 if another device won
.equ LOOK 24000         # 400 us, less than any low
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od
        do 1 { now: dz }
loop:   pull x, 0
free:   mov h, free
        mov p, LOOK
        do 1 { now: }
        do 16 { p: is1 }        # 12 ms of silence, 5 bits long
        do 14 { p: is1 }
        mov h, lost
        mov p, 55500
        mov q, 48000
        do 1 { now: d0 }
        do 3 { p: }
        do 1 { p: dz }          # 3.7 ms low, 0.8 high
byte:   shl y, x, 1
        and y, 0x1fe
        shr z, x, 8
        or y, z                 # byte, then a 1 at end of a frame
        mov z, 9
bit:    shr io, y, 8
        mov p, 36000
        do 1 { q: d0 ; p: put } # low 0.6 ms for a 1, 1.5 for a 0
        mov p, 27000
        mov q, 54000
        shl y, 1
        do 1 { p: isout ; p: dz } # at 1.05 ms only another initiator pulls a 1 low
        dec z, bit
        mov p, 36000
        do 1 { q: d0 ; p: dz }
        mov p, 27000
        do 1 { p: get ; p: }
        push 1, io
        bset x, 8, loop
        pull x, 0
        jmp byte
lost:   do 1 { now: dz }
        mov y, 2
        push 1, y
drop:   bset x, 8, loop
        pull x, 0
        jmp drop
