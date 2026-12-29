# joybus console for n64 and gamecube pads on uio0
# queue 0 takes reply length plus 0x100 times command length, then command bytes
# queue 1 gives reply bytes, then 0x100, or 0x200 if a pad stops early
.equ US 60
.equ LIMIT 6000         # 100 us of silence from a pad
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mov h, lost
loop:   mode od
        pull x, 0
        shr z, x, 8
        and x, 255
        mov p, US
        mov q, 2*US
        pull y, 0
        do 1 { now: }
        jmp first
byte:   pull y, 0
first:  rev y, y, 8
        or y, 0x100             # ends up alone after 8 shifts
bit:    mov io, y
        do 1 { p: d0 ; p: put } # low 1 us for a 1, 3 us for a 0
        shr y, 1
        do 1 { q: dz }
        bne y, 1, bit
        dec z, byte
        do 1 { p: d0 ; p: dz }  # stop bit
        mov p, 2*US
        mov q, LIMIT
        mode od limit
        beq x, 0, done
read:   do 8 { fall: ; p: get }
        mov y, io
        push 1, y
        dec x, read
        do 1 { fall: ; rise: }  # its stop bit
done:   mov y, 0x100
        push 1, y
        jmp loop
lost:   do 1 { now: dz }
        mov y, 0x200
        push 1, y
        jmp loop
