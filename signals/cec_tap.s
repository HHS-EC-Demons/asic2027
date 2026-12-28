# hdmi cec listener on uio0, drives nothing
# queue 1 gives bytes of each frame, plus 0x100 on its last one
.equ LIMIT 60000        # 1 ms

        wire in=uio0 ck=uio0
        mov h, idle
idle:   mode
        do 1 { fall: }
        mov p, 27000
        do 7 { p: is0 }         # 3.15 ms low can only be a start bit
        mov q, LIMIT
        do 1 { rise: }
        mode limit
byte:   mov z, 10               # a mark for a last byte and an answer follow each byte
bit:    mov p, 63000
        do 1 { fall: ; p: get } # look at 1.05 ms
        shl x, 1
        or x, io
        mov p, 45000
        do 1 { p: }             # a next bit falls within LIMIT of 1.8 ms
        dec z, bit
        shr y, x, 2
        and y, 0xff
        and z, x, 2
        shl z, 7
        or y, z
        push 1, y
        bset x, 1, idle
        jmp byte
