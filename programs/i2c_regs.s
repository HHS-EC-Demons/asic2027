# i2c target at address ADDR, 16 registers of 8 bits at data words 0 to 15
# first written byte picks a register, scl uio2, sda uio3
.equ ADDR 0x50
.equ STILL 4              # clocks, so pulses of up to 50 ns stay out

        mode od
        clean net0, uio2, STILL
        clean net1, uio3, STILL
        mov z, 0
quiet:  mov h, quiet
        wire in=net0 ck=net1 out=uio3
        do 1 { now: dz }
        do 1 { fall: is1 }      # start, sda falls while scl is high
begin:  wire in=net1 ck=net0 out=uio3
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
read:   mov h, quiet            # no ack ends a read
more:   ld io, [z]
        do 8 now { fall: put ; rise: }
        do 1 { fall: dz }
        add z, 1
        and z, 15
        do 1 { rise: is0 }
        do 1 { fall: }
        jmp more
moved:  do 1 { now: get }       # sda moved while scl was high
        mov x, io
        bset x, 0, quiet        # sda rose, so stop
        jmp begin               # sda fell, so start again
