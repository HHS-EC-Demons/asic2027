# i2c target at address ADDR, 16 registers of 8 bits at data words 0 to 15
# first written byte picks a register, scl uio2, sda uio3
.equ ADDR 0x50

        mode od
        mov z, 0
quiet:  mov h, quiet
        wire in=uio2 ck=uio3 out=uio3
        do 1 { now: dz }
        do 1 { fall: is1 }      # start, sda falls while scl is high
begin:  wire in=uio3 ck=uio2 out=uio3
        mov h, moved
        do 8 { rise: get ; fall: issame }
        mov x, io
        shr y, x, 1
        bne y, ADDR, quiet
        do 1 { now: d0 }
        do 1 { rise: ; fall: dz }
        bset x, 0, read
        do 8 { rise: get ; fall: issame }
        mov z, io
        and z, 15
        do 1 { now: d0 }
        do 1 { rise: ; fall: dz }
write:  do 8 { rise: get ; fall: issame }
        mov x, io
        st x, [z]
        do 1 { now: d0 }
        do 1 { rise: ; fall: dz }
        add z, 1
        and z, 15
        jmp write
read:   ld io, [z]
        add z, 1
        and z, 15
        mov h, quiet            # nack ends a read
        do 8 now { fall: put ; rise: }
        do 1 { fall: dz ; rise: is0 }
        do 1 { fall: }
        jmp read
moved:  mov x, pins             # sda moved while scl was high
        bset x, 3, quiet        # sda rose, so stop
        jmp begin               # sda fell, so start again
