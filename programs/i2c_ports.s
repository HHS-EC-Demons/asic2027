# twelve 8 bit ports on one bus, scl uio2, sda uio3
# port n answers at address BASE plus n and is data word n, a write sets it and a read gets it
# one copy per address waits before an address begins, and wrong ones end by themselves
.equ BASE 0x20
.equ PORTS 12
.equ STILL 4              # clocks, two more threads keep pulses of up to 50 ns out
.word 0 0 0 0 0 0 0 0 0 0 0 0 0

        mode od
        mov p, STILL
        spawn scl
        spawn sda
        wire in=net1 ck=net0 out=uio3
moved:  mov h, other            # after a start or a stop
        fork PORTS
        add io, x, BASE
        do 7 { rise: ismatch }
        mov h, moved
        do 1 { rise: get ; fall: }
        mov z, x
        mov y, io
        do 1 { now: d0 }
        do 1 { rise: ; fall: dz }
        bset y, 0, read
write:  do 8 { rise: get ; fall: issame }
        mov x, io
        do 1 { now: d0 }
        st x, [z]
        do 1 { rise: ; fall: dz }
        jmp write
read:   mov h, other            # no ack ends a read
        ld io, [z]
        do 8 now { fall: put ; rise: }
        do 1 { fall: dz ; rise: is0 }
        do 1 { fall: }
        jmp read

other:  mov h, moved            # until sda moves while scl is high
skip:   do 8 { rise: get ; fall: issame }
        mov y, io
        jmp skip

scl:    wire in=uio2 ck=uio2 out=net0
        jmp steady
sda:    wire in=uio3 ck=uio3 out=net1
steady: do 1 stream now { edge: ; p: dcopy }    # level a moment after each edge
        sync
