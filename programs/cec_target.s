# hdmi cec follower on uio0
# queue 1 gives bytes of each frame for ADDR or for all, plus 0x100 on its last one
.equ ADDR 4
.equ LIMIT 60000        # 1 ms
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mov h, idle
idle:   mode od
        do 1 { now: dz }
        do 1 { fall: }
        mov p, 27000
        do 7 { p: is0 }         # 3.15 ms low can only be a start bit
        mov q, LIMIT
        mode od limit
        do 1 { rise: }
        mov y, 0
byte:   mov z, 9
bit:    mov p, 63000
        do 1 { fall: ; p: get } # look at 1.05 ms
        shl x, 1
        or x, io
        mov p, 45000
        do 1 { p: }             # a next bit falls within LIMIT of 1.8 ms
        dec z, bit
        bne y, 0, mine
        shr y, x, 1
        and y, 15
        beq y, 15, mine         # for all
        bne y, ADDR, idle
        or y, 16                # so address 0 differs from no address
mine:   beq y, 15, all
        do 1 { fall: d0 ; p: }
        do 1 { p: dz }          # ack is 1.5 ms low
        mov p, 18000
        jmp give
all:    do 1 { fall: ; p: }     # nobody acks a frame for all
        do 1 { p: }
        mov p, 18000
give:   do 1 { p: }
        shl z, x, 8
        and z, 0x100
        shr x, 1
        and x, 0xff
        or x, z
        push 1, x
        bset x, 8, idle
        jmp byte
