# i2c target at address ADDR whose answers come from a host, scl uio4, sda uio5
# queue 3 gives 0x100 plus an address byte after each start, then each byte written, queue 2 takes bytes to read
.equ ADDR 0x50
.equ STILL 4              # clocks, so pulses of up to 50 ns stay out
.equ TURN 0               # 1 answers after a second start of a message even without a read bit

        mode od
        clean net0, uio4, STILL
        clean net1, uio5, STILL
quiet:  mov h, quiet
        mov p, 0
        wire in=net0 ck=net1 out=uio5
        do 1 { now: dz }
        do 1 { fall: is1 }      # start, sda falls while scl is high
begin:  wire in=net1 ck=net0 out=uio5
        mov h, moved
        do 8 { rise: get ; fall: issame }
        mov x, io
        shr y, x, 1
        bne y, ADDR, quiet
        do 1 { now: d0 }
        or z, x, 0x100
        push 3, z
        do 1 { rise: ; fall: dz }
        or x, p
        bset x, 0, read
write:  do 8 { rise: get ; fall: issame }
        mov x, io
        do 1 { now: d0 }
        push 3, x
        do 1 { rise: ; fall: dz }
        jmp write
read:   mov h, quiet            # no ack ends a read
more:   pull io, 2
        do 8 now { fall: put ; rise: }
        do 1 { fall: dz }
        do 1 { rise: is0 }
        do 1 { fall: }
        jmp more
moved:  do 1 { now: get }       # sda moved while scl was high
        mov x, io
        bset x, 0, quiet        # sda rose, so stop
        mov p, TURN
        jmp begin               # sda fell, so start again
